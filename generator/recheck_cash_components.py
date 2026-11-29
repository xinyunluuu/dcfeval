"""Offline Q09 review for a sourced cash aggregate or its two FY2025 components."""
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

sys.path.insert(0, '/tests')
from grade import EV, EQ, OUT, PX, close, oracle, parsebook, tol, value, verification

SOURCE = Path('/review/source.txt')
AMOUNTS = {'cash_equivalents': (4812, 14265), 'short_term_investments': (4816, 23151)}
SHOCK = 137


def component_cells(book):
    source = {}
    for line in SOURCE.read_text().splitlines():
        number, item = line.split('\t', 1)
        source[int(number[1:])] = item.strip()
    assert source[4810] == 'Cash and cash equivalents'
    assert source[4815] == 'Short-term investments'
    assert all(float(source[n].replace(',', '')) == expected for n, expected in AMOUNTS.values())
    pairs = {}
    for doc, citation, address in book['Map'].iter_rows(min_row=2, max_col=3, values_only=True):
        if str(doc).strip().upper().removesuffix('.TXT') != 'INT25':
            continue
        span = re.fullmatch(r'L(\d+)(?:\s*[-–—]\s*L(\d+))?', str(citation).strip(), re.I)
        if not span:
            continue
        start, end = int(span[1]), int(span[2] or span[1])
        if end - start not in range(24):
            continue
        for name, (line, expected) in AMOUNTS.items():
            if not start <= line <= end:
                continue
            sheet, sep, cell = str(address).rpartition('!')
            sheet, cell = sheet.strip("'"), cell.replace('$', '')
            if sep and sheet in book and re.fullmatch(r'[A-Za-z]{1,3}[1-9]\d*', cell):
                if close(book[sheet][cell].value, expected, 1e-8):
                    pairs.setdefault(name, set()).add((sheet, cell))
    if set(pairs) != set(AMOUNTS) or any(len(addrs) != 1 for addrs in pairs.values()):
        return {}
    mapping = {k: next(iter(v)) for k, v in pairs.items()}
    return mapping if len(set(mapping.values())) == 2 else {}


def review(path, truth, official):
    original = verification(path, truth)
    for k in ('reward', 'total', 'checks', 'missing'):
        assert original[k] == official[k], k
    book = load_workbook(path)
    mapping = component_cells(book) if 'cash' not in parsebook(book, truth) else {}
    res = {'official_score': original['total'], 'official_reward': original['reward'],
           'offline_score': original['total'], 'offline_reward': original['reward'],
           'component_cells': mapping, 'probes': {}}
    fixed = value(truth)
    if not mapping:
        return res
    assert sum(expected for _, expected in AMOUNTS.values()) == fixed['cash']
    gold = oracle(truth, {**fixed, 'cash': fixed['cash'] + SHOCK})
    base, expected = original['observed']['base'], original['expected']['base']
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        out = work/'recalc'
        out.mkdir()
        edited = []
        for name, (sheet, cell) in mapping.items():
            branch = load_workbook(path)
            branch[sheet][cell] = branch[sheet][cell].value + SHOCK
            p = work/f'{name}.xlsx'
            branch.save(p)
            edited.append(p)
        subprocess.run(['soffice', '-env:UserInstallation='+(work/'profile').as_uri(), '--headless',
                        '--convert-to', 'xlsx:Calc MS Excel 2007 XML', '--outdir', str(out),
                        *map(str, edited)], check=True, capture_output=True, timeout=260)
        for p in edited:
            observed = load_workbook(out/p.name, data_only=True)
            after = {k: observed['Out'][k].value for k in OUT}
            sheet, cell = mapping[p.stem]
            assert observed[sheet][cell].value == AMOUNTS[p.stem][1] + SHOCK
            misses = [k for k in OUT if not close(after[k], gold[k], tol(k))]
            delta = {k: after[k] - base[k] for k in (EV, EQ, PX)}
            delta_misses = [k for k in OUT if not close(after[k]-base[k], gold[k]-expected[k], tol(k))]
            res['probes'][p.stem] = {'shock': SHOCK, 'delta': delta, 'level_misses': misses,
                                     'delta_misses': delta_misses, 'output_cells': len(OUT)}
    checks = original['checks']
    fail = {k for k, (_, points, awarded) in checks.items() if points != awarded}
    only_interface = {'cash.evidence', 'cash.value', 'capital_structure'}
    scenarios_ok = all(not misses for scenario, misses in original['absolute_misses'].items() if scenario != 'equitycash')
    probes_pass = all(not p['level_misses'] and not p['delta_misses'] for p in res['probes'].values())
    if fail == only_interface and original['missing'] == {'equitycash': ['cash']} and scenarios_ok and probes_pass:
        res.update(offline_score=100, offline_reward=1)
    return res


if __name__ == '__main__':
    truth = json.loads(Path('/tests/truth.json').read_text())
    for label in ('ds', 'gpt'):
        folder = Path('/review')/label
        official = json.loads((folder/'scorecard.json').read_text())
        record = review(folder/'output.xlsx', truth, official)
        (Path('/result')/(label+'.json')).write_text(json.dumps(record, indent=2)+'\n')
