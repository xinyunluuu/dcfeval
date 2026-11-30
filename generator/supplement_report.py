"""Publish the v4.1 model supplement and the consolidated 12-task result table."""
import csv
from pathlib import Path

from summary import ROOT, NAMES, j

VERSION = ROOT/'release-v4.1'
FRONTIER = VERSION/'frontier'
MODELS = {'ds':'DeepSeek V4 Pro','gpt':'GPT-5.6 Sol'}
FOCUS = {'Q04':'q04-ms24','Q10':'q10-int25'}
RETRY = FRONTIER/'q10-gpt-retry'


def label(reward):
    return {1:'通过',0:'未通过'}.get(reward,'无有效回执')


def fmt(number):
    return '—' if number is None else f'{number:g}'


def publish():
    plan = j(FRONTIER/'preflight.json')
    receipts = {p.stem:j(p) for p in (FRONTIER/'receipts').glob('*.json')}
    assert set(receipts)==set(plan['jobs']) and len(receipts)==4
    original_q10 = receipts['v41-gpt-q10-int25']
    retry = j(RETRY/'receipt.json') if (RETRY/'receipt.json').is_file() else None
    if retry is not None:
        assert not original_q10['valid'] and not original_q10['submitted']
        assert (retry['model'],retry['task'])==('gpt',FOCUS['Q10']) and retry['checksum']==original_q10['checksum']
        receipts['v41-gpt-q10-int25']=retry
    archive = j(VERSION/'archived-replay/results.json')
    rows = {}
    lines = ['# v4.1 模型实测与整套成绩','',
             'Q04 和 Q10 以 v4.1 经营题面重新投放。两家沿用原 API 路由、Terminus-2、48 轮和引擎限制，初始投放各题各一次。'
             '下表的诊断分为 100 分制，整题以 Harbor reward 判定。[预检与配置差异](preflight.json)','',
             '| 新投放题目 | 模型 | 诊断分 | 严格结果 | Excel | 取数 /20 | 经营假设 /15 | 条件计算 /35 | 基准估值 /15 | 联动 /15 |',
             '|---|---|---:|---|---|---:|---:|---:|---:|---:|']
    axes = ('facts','assumptions','conditional','outcomes','editable')
    for number in range(1,13):
        question=f'Q{number:02}'
        for model,name in MODELS.items():
            if question in FOCUS:
                trial=receipts[f'v41-{model}-{FOCUS[question]}']
                assert trial['task']==FOCUS[question] and trial['model']==model
                workbook='[已交](../../'+trial['path']+'/artifacts/app/output.xlsx)' if trial['submitted'] else '未提交'
                reference='../../'+trial['path']+('/verifier/scorecard.json'
                        if not trial['error'] and 'verifier/scorecard.json' in trial['files'] else '/result.json')
                score=trial['score'] if trial['submitted'] and trial['valid'] else None
                reward=trial['reward']
                scores=(trial['axes'] or {}) if score is not None else {}
                if score is not None:
                    assert abs(sum(scores.values())-score)<1e-6
                status=f"运行异常 ({trial['error']})" if trial['error'] else label(reward)
                state=f'{status} · [回执]({reference})'
                metrics=' | '.join(fmt(scores.get(k)) for k in axes)
                lines.append(f'| {question} | {name} | {fmt(score)} | {state} | {workbook} | {metrics} |')
                origin='v4.1 接口异常后重测' if retry is trial else 'v4.1 当次投放'
                rows[(question,model)]=(score,reward,origin,reference,status)
            else:
                previous=archive[f'{question}-{model}']
                assert previous['contract']=='release-v4.1'
                rows[(question,model)]=(previous['score'],previous['reward'],'同题面存档卷离线复评','../'+previous['receipt'],label(previous['reward']))

    lines.extend(['','## 最终 12 题逐项成绩','',
                  '每家模型的总表使用两道 v4.1 新试次的回执和十份题面及公开材料相同的存档答卷。十份存档卷采用既有离线复评，Q12 使用该题独立的诊断契约。'
                  'Q09 按统一自动验收口径，次年才计外部销量增幅的旧卷审议见版本说明。[版本说明](../版本说明.md)','',
                  '| 题目 | DeepSeek V4 Pro | GPT-5.6 Sol | 答卷来源 |','|---|---:|---:|---|'])
    for number,name in enumerate(NAMES,1):
        question=f'Q{number:02}'
        values=[rows[(question,m)] for m in MODELS]
        scores=[f'{fmt(score)} · {status} [回执]({url})' for score,_,_,url,status in values]
        source=values[0][2] if values[0][2]==values[1][2] else 'DeepSeek 当次投放，GPT 接口报错后单次重测'
        lines.append('| '+' | '.join([f'{question} {name}',*scores,source])+' |')
    lines.extend(['','## 通过率',''])
    for model,name in MODELS.items():
        data=[row for (_,m),row in rows.items() if m==model]
        strict=sum(r[1]==1 and r[4]=='通过' for r in data)
        valid=sum(r[4] in ('未通过','通过') for r in data)
        current=sum(rows[(q,model)][1]==1 for q in FOCUS)
        lines.append(f'- {name} 严格通过 {strict}/{valid} 道有有效成绩的题，整套共 12 题。新版两题的通过数为 {current}。')
    lines.extend(['','初始投放、v3 投放以及原卷离线回执按版本保存。[逐题 CSV](逐题成绩.csv)'])
    if retry is not None:
        first='../../'+original_q10['path']+'/result.json'
        lines.extend(['','GPT 的 Q10 首次出现接口异常且未交表。同一题面和配置另做一次，表中采用重测回执。'
                      f'[首次失败回执]({first}) · [重测预检](q10-gpt-retry/preflight.json) · [重测回执](q10-gpt-retry/receipt.json)'])
    diagnosis=FRONTIER/'失分观察.md'
    if diagnosis.is_file():
        notes=diagnosis.read_text().strip()
        if retry is not None:
            notes='\n'.join(line.replace('**Q10 GPT**','**Q10 GPT 首次试次**') if 'InternalServerError' in line else line
                            for line in notes.splitlines())
        lines.extend(['','## 新答卷的失分观察','',notes])
    (FRONTIER/'实测结果.md').write_text('\n'.join(lines)+'\n')
    with (FRONTIER/'逐题成绩.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['题目','模型','诊断分','Harbor reward','答卷来源','评分回执','状态'])
        for (question,model),row in rows.items():
            w.writerow([question,MODELS[model],*row])


if __name__=='__main__':
    publish()
