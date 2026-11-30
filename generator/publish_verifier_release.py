"""Publish tested verifier rules and preserve the historical scoring records."""
import csv
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from verifier_release import ARCHIVED, BASE, DEST, ROOT, j, sha


def publish():
    new = j(DEST/'results.json')
    original = j(ARCHIVED/'frozen-replay.json')
    ambiguity = j(DEST/'待裁决口径.json')
    source = j(DEST/'manifest.json')
    configs = j(DEST/'preflight.json')
    assert configs['model_api_calls']==0
    assert source['base_manifest']==sha(BASE/'manifest.json')
    assert all(row['expected'] in (None,row['reward']) for row in new.values())
    assert set(original)=={key for key,row in new.items() if row['kind']=='archive'}
    assert len([r for r in new.values() if r['kind']=='oracle' and r['reward']==1])==12
    assert all(sha(Path(row['workbook']))==row['workbook_sha256'] for row in configs['jobs'].values())
    for task, files in j(BASE/'manifest.json')['hashes'].items():
        assert all(sha(BASE/'DCFEval'/task/file)==digest for file,digest in files.items())
    checks = {
        'negative-cash-unused-part': {'cash.value':True,'capital_structure':False},
        'negative-cash-cancellation': {'cash.evidence':True,'cash.value':False},
        'negative-cash-wrong-year': {'cash.evidence':False,'cash.value':False},
        'negative-cash-unrelated-composite': {'cash.evidence':False},
        'negative-budget-conflicting-duplicate': {'valuation_policy':False},
        'negative-disney-wrong-year': {'group.source':False},
        'negative-disney-wrong-note': {'invest.source':False},
        'negative-amortization-different-year': {'histprod.evidence':False},
        'negative-cash-rounded-value': {'cash.evidence':True,'cash.value':False},
    }
    for key, tests in checks.items():
        card=j(DEST/new[key]['receipt'])
        for test, must_pass in tests.items():
            check=card['checks'][test]
            passed=check['earned']==check['possible'] if isinstance(check,dict) else check[1]==check[2]
            assert passed==must_pass,(key,test,check)
    q09=j(DEST/new['Q09-gpt']['receipt'])
    assert len(q09['split_bindings']['cash'])==2
    assert not q09['absolute_misses']['equitycash.cash.part2']
    ds_q09=j(DEST/new['Q09-ds']['receipt'])
    assert ds_q09['manual_review']==ambiguity['q09-int25'] and ds_q09['reward']==0
    assert j(ARCHIVED/'定向复算/Q09-ds/result.json')['reviewed_reward']==1
    changed=[key for key,row in original.items() if row['score']!=new[key]['score']]
    npos=sum(r['kind']=='positive' for r in new.values())
    nneg=sum(r['kind']=='negative' for r in new.values())
    with (DEST/'原卷回归.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['答卷','冻结分','冻结reward','v3.1自动分','v3.1自动reward','标记','回执'])
        for key in sorted(original):
            n,r=original[key],new[key]
            note=ambiguity.get(configs['jobs'][key]['task'],{}).get('code','')
            w.writerow([key,n['score'],n['reward'],r['score'],r['reward'],note,r['receipt']])
    lines=[
        '# v3.1 评分器修订与原卷回归', '',
        'v3.1 由实际投放的 v3 冻结任务构建。题面、公开材料、参考工作簿、数值金标和容差均校验一致。原 24 份答卷逐份复算，旧回执用于对照。第 12 题沿用自己的评分契约。','',
        '## 评分器规则','',
        '- 按财报标识和登记的事实位置识别等价出处。同一自产内容摊销可引用另一处年报表格。四舍五入的现金披露可认作出处，精确取值单独检查。',
        '- 预算来源重复填写编号时，接受同一行上完全相符的预算文件和编号。冲突编号、未知来源或缺失地址仍会失分。',
        '- 合计可登记成一个可编辑值，也可拆成多个有来源的可编辑输入。评分器核对每个分项的值和出处，并分别改动各分项重算所有公开输出。',
        '- 酒店题接受带扩展名的 K24 文件和可定位集团收入的报表同义标签。错误财年、附注和数值仍会失分。','',
        '## 回归结果','',
        f'- 12 份参考解全通过，{npos} 个正例全部通过，{nneg} 个反例全部拦截。反例包含错年、预算编号冲突、合计正确但分项填错，以及分项登记后未接入估值公式。',
        f'- 原卷中 {len(changed)} 份的自动分修正。自动严格通过数为 DeepSeek 2/12、GPT 1/12。Q09 的 DeepSeek 100 分另有口径审议回执，纳入后为 3/12 对 1/12。','',
        '| 原卷 | v3 → v3.1 | 通过 |','|---|---:|---|',
    ]
    for key in changed:
        a,b=original[key],new[key]
        lines.append(f"| {key} | {a['score']:g} → {b['score']:g} | {'通过' if b['reward'] else '未通过'} |")
    lines += [
        '', 'Q10-GPT 的事实项按该题原权重补回 5 分。上一轮定向复核套用了 Q09 的 4 分权重，因此当时报告为 60。新版回执为 61。',
        '', '## 待裁决题意','',
        '- **Q09** 公开题面支持首年改价格、次年起量增。原金标首年同时量增。自动回执沿用原金标并标记 Q09_FIRST_YEAR_VOLUME。对 DeepSeek 原卷，次年起量增的审议回执为 100 分，八个情景全通过。GPT 原卷采用原金标口径，用通用拆项规则自动通过。',
        '- **Q10** v3 的历史补助锚年度和维护投入时点也有歧义。自动回执附待裁决标记，已独立验证的现金出处和拆项仍正常计分。新版经营材料题已有单独的参考与对照验证流程。','',
        '[验收预检](preflight.json) · [全量回归](results.json) · [逐卷 CSV](原卷回归.csv) · [题意标记](待裁决口径.json)','',
        '在装有冻结镜像和项目原卷的工作区，从项目根目录运行 python3 generator/verifier_release.py --verify-existing 可重放。新增发布目录用 --output。'
    ]
    (DEST/'评分器回归报告.md').write_text('\n'.join(lines)+'\n')
    archive=ROOT/'DCF12-v3.1-评分器与回归.zip'
    tmp=archive.with_suffix('.tmp')
    with ZipFile(tmp,'w',ZIP_DEFLATED) as z:
        for p in sorted(DEST.rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts:
                z.write(p,p.relative_to(ROOT))
        for name in ('reviewed_grader.py','reviewed_pilot.py','verifier_evidence.py','verifier_release.py',
                     'verifier_fixtures.py','publish_verifier_release.py','run_suite.py'):
            p=ROOT/'generator'/name
            z.write(p,p.relative_to(ROOT))
        for p in (ARCHIVED/'定向复算/Q09-ds/result.json',ARCHIVED/'定向复算/preflight.json',ARCHIVED/'frozen-replay.json'):
            z.write(p,p.relative_to(ROOT))
    with ZipFile(tmp) as z:
        assert z.testzip() is None
        assert z.read(str((DEST/'manifest.json').relative_to(ROOT)))==(DEST/'manifest.json').read_bytes()
        assert len(z.namelist())==len(set(z.namelist()))
    tmp.replace(archive)
    print(len(original), npos, nneg, changed, archive)


if __name__=='__main__':
    publish()
