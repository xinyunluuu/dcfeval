"""Describe archived workbook observations separately from the formal delivery score."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return json.loads(path.read_text())

def list_text(names):
    return '、'.join(sorted(names)) or '无'

def main():
    submissions = read(ROOT / 'comparison.json')
    baseline = {(r['n'], r['model']): r for r in read(ROOT / 'base-nine.json')}
    assert len(submissions) == len(baseline) == 24
    rows = []
    for r in submissions:
        n = r['n']
        if n == 12:
            folder = ROOT / 'frozen/intel12'
            if not folder.exists():
                folder = ROOT.parent / 'intel-altera-dcf-v2/harbor'
            name = 'deepseek.json' if r['model'] == 'ds' else 'gpt56.json'
            d = read(folder / 'regrades/intel12-contract-v3/reports' / name)
            cases = set(d['absolute_misses']) - {'base', 'offset'}
            observed = d['observations']
        else:
            path = r['regraded_path'] or str(Path(r['trial']) / 'verifier/scorecard.json')
            d = read(ROOT / path)
            cases = set(d.get('expected', d.get('gold', {}))) - {'base'}
            observed = d['observed']
        evidence = [v for k, v in d['checks'].items() if k.endswith(('.source', '.evidence'))]
        assert evidence
        hits = sum((v[2] if isinstance(v, list) else v['earned']) > 0 for v in evidence)
        skipped = cases - observed.keys()
        assert skipped == set(d['missing']), (n, skipped, d['missing'])
        misses = d.get('absolute_misses', d.get('mismatches', {}))
        executed = cases & observed.keys()
        unmatched = {k for k in executed if misses[k]}
        purpose = {4:'选择披露锚',5:'可比活动推导转化率区间',6:'预批排期选择与执行',
                   10:'预批建设方案选择与执行',12:'交易范围及股权桥识别'}.get(n,'给定政策下建模')
        rows.append([n, r['model'], r['score'], r['reward'], purpose, '未测独立设定',
                     baseline[n,r['model']]['correct_baseline_outputs'],len(evidence),hits,
                     len(cases),len(executed),len(executed-unmatched),list_text(unmatched),list_text(skipped),
                     '正常化年上限披露不充分；相关偏差单列' if n==10 else ''])
    with (ROOT/'能力诊断.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['题号','模型','原诊断分','正式reward','本题判断空间','资本成本与永续增长判断',
                         '九个基准估值数相符项数','出处检查项数','原评分器接受的出处项数',
                         '改值情景数','成功执行数','执行后所有所查绝对数相符的情景数',
                         '已执行但存在绝对值差异的情景','因输入未定位而未执行的情景','归因备注'])
        writer.writerows(rows)
if __name__ == '__main__':
    main()
