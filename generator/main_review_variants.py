"""Independent offline probes for concrete issues found during cohort review."""
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

sys.path.insert(0, '/tests')
def read(path):
    return json.loads(Path(path).read_text())


def source_lines(path):
    lines = {}
    for line in Path(path).read_text().splitlines():
        number, text = line.split('\t', 1)
        lines[int(number[1:])] = text.strip()
    return lines


def track_scenarios(workbook, cases, cells):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        dest = work/'calc'
        dest.mkdir()
        books = []
        for scenario, edits in cases.items():
            book = load_workbook(workbook)
            for sheet, cell, new_value in edits:
                book[sheet][cell] = new_value
            book_path = work/f'{scenario}.xlsx'
            book.save(book_path)
            books.append(book_path)
        subprocess.run(['soffice','-env:UserInstallation='+(work/'profile').as_uri(),'--headless',
                        '--convert-to','xlsx:Calc MS Excel 2007 XML','--outdir',str(dest),
                        *map(str,books)], capture_output=True, check=True, timeout=240)
        return {p.stem:{k:load['Out'][k].value for k in cells}
                for p in books for load in [load_workbook(dest/p.name,data_only=True)]}


def cash(book_path, case, raw):
    from grade import OUT, close, tol
    source = source_lines('/review/text.txt')
    assert (source[4810], source[4812], source[4815], source[4816]) == (
        'Cash and cash equivalents', '14,265', 'Short-term investments','23,151')
    book = load_workbook(book_path)
    cells = [('B21', 14265, 'L4812'),('B22',23151,'L4816')] if case=='Q10-gpt' else [('B16',37416,'L4812+L4816')]
    linked = {(str(src).strip(),str(ref).strip(),str(addr).replace('$',''))
              for src,ref,addr in book['Map'].iter_rows(min_row=2,max_col=3,values_only=True)}
    assert all(book['Inputs'][cell].value==val and ('INT25',ref,'Inputs!'+cell) in linked for cell,val,ref in cells)
    assert sum(val for _,val,_ in cells)==37416
    edits = {cell:[('Inputs',cell,val+137)] for cell,val,_ in cells}
    after = track_scenarios(book_path,edits,OUT)
    base = raw['observed']['base']
    expected = {k: 137 if k=='B8' else 137/4994 if k=='B9' else 0 for k in OUT}
    result = {scenario:{'delta':{k: row[k]-base[k] for k in ('B7','B8','B9')},
                'misses':[k for k in OUT if not close(row[k]-base[k],expected[k],tol(k))]}
              for scenario,row in after.items()}
    return {'criteria':'correct sourced components; probe at submitted baseline',
            'fact_credit':4,'probe':result,
            'reviewed_points':raw['total']+4,'reviewed_reward':0}


def review(book_path, case, raw):
    if case in ('Q05-ds','Q05-gpt'):
        import pilot
        original = Path('/tests/pilot.py').read_text()
        old = "bind[k][2].upper()=='K24'"
        assert original.count(old)==1
        changed = original.replace(old, "bind[k][2].upper().removesuffix('.HTM')=='K24'")
        old = "  if k in ('rooms','occ'):validrow="
        assert changed.count(old)==1
        changed = changed.replace(old, r"""  if k=='group' and close(v[k],f['value'],1e-8):
   validrow=validrow or bool(re.search(r'^consolidated statements of income\s*[^a-z0-9]+\s*revenues(?:\s+fy2024)?$',st))
  if k in ('rooms','occ'):validrow=""")
        src_scope = {}
        exec(compile(changed,'/tests/pilot.py','exec'),src_scope)
        with TemporaryDirectory() as tmp:
            spot = Path(tmp)/'review.json'
            src_scope['score'](Path(book_path),read('/tests/instance.json'),spot)
            score = read(spot)
        assert score['observed']==raw['observed']
        assert all(old['earned']==score['checks'][k]['earned'] for k,old in raw['checks'].items() if not k.endswith('.source'))
        return {'reviewed_points':score['total'],'reviewed_reward':int(score['passed']),
                'checks_recovered':[k for k,v in score['checks'].items() if v['earned']>raw['checks'][k]['earned']]}
    if case in ('Q10-gpt','Q11-ds'):
        return cash(book_path,case,raw)
    truth = read('/tests/truth.json')
    from grade import OUT, verification, tol
    if case in ('Q02-gpt','Q07-gpt'):
        lines = source_lines('/review/text.txt')
        if case == 'Q02-gpt':
            fact, alternative = 'cash', 3127
            assert 'totaled $75.5 billion' in lines[3127] and lines[3502]=='75,543'
        else:
            fact, alternative = 'histprod', 5883
            assert lines[5882]=='Produced content' and lines[5883]=='(10,454)' and lines[9726]=='10,454'
        truth['facts'][fact]['equiv'].append(alternative)
        revised = verification(book_path, truth)
        assert revised['observed']['base']==raw['observed']['base']
        return {'reviewed_points':revised['total'],'reviewed_reward':revised['reward'],
                'checks_recovered':[k for k,v in revised['checks'].items() if v[2]>raw['checks'][k][2]],
                'checks_lost':[k for k,v in revised['checks'].items() if v[2]<raw['checks'][k][2]],
                'missing_before':raw['missing'],'missing_after':revised['missing']}
    if case.startswith('Q09'):
        before = dict(truth['nodes'])
        for key in range(1,7):
            name = f'outside{key}'
            idx = next(i for i,n in enumerate(truth['nodes']) if n[0]==name)
            power = min(key,5)
            formula = before[name]
            assert f'(1+exvol)**{power}' in formula
            truth['nodes'][idx][1] = formula.replace(f'(1+exvol)**{power}',f'(1+exvol)**{power-1}')
        revised = verification(book_path,truth)
        return {'reviewed_points':revised['total'],'reviewed_reward':revised['reward'],
                'misses':revised['absolute_misses'],'relevant_base':{k:revised['expected']['base'][k] for k in ('B9','B12','B15')}}
    if case=='Q06-ds':
        import grade
        original_parse = grade.parsebook
        def parse(book,d):
            normalized = []
            for a,b,_,e in book['Map'].iter_rows(min_row=2,max_col=4):
                code=str(b.value)
                if code in d['ic'] and a.value==code and e.value==f'投委会预算.csv:{code}':
                    normalized.append(code)
                    a.value='IC'
            assert len(normalized)>0
            return original_parse(book,d)
        grade.parsebook = parse
        revised = grade.verification(book_path,truth)
        assert revised['observed']['base']==raw['observed']['base']
        return {'reviewed_points':revised['total'],'reviewed_reward':revised['reward'],
                'missing_before':raw['missing'],'missing_after':revised['missing'],
                'checks_recovered':[k for k,v in revised['checks'].items() if v[2]>raw['checks'][k][2]],
                'checks_lost':[k for k,v in revised['checks'].items() if v[2]<raw['checks'][k][2]],
                'probe_misses':revised['absolute_misses']}
    if case in ('Q01-gpt','Q08-gpt','Q11-gpt','Q06-gpt'):
        addr, old, fixed = {'Q01-gpt':('C25',7433.038381,7434),
            'Q08-gpt':('C20',1785.288846,1791),'Q11-gpt':('C8',4995,4994),
            'Q06-gpt':('C12',1810.939306,1812)}[case]
        assert load_workbook(book_path)['Inputs'][addr].value==old
        edited = track_scenarios(book_path, {'shares':[('Inputs',addr,fixed)]}, OUT)['shares']
        ref = raw['expected']['base']
        obs = raw['observed']['base']
        return {'counterfactual_only':True,'input':{'from':old,'to':fixed,'address':addr},
                'base_price_after':edited['B9'], 'base_price_before':obs['B9'],
                'expected_price':ref['B9'],
                'base_remaining_misses':[k for k in OUT if not isinstance(edited[k],(int,float)) or abs(edited[k]-ref[k])>tol(k)]}
    raise KeyError(case)


if __name__=='__main__':
    key=sys.argv[1]
    result=review('/app/submission.xlsx',key,read('/review/raw.json'))
    Path('/review/result/result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
