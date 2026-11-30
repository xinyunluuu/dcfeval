"""Publish the per-workbook review using replay receipts as the source of scores."""
import csv
from pathlib import Path

from summary import ROOT, NAMES, j

REVIEW = ROOT/'冻结实测/主集逐卷复核'


def render():
    official = j(REVIEW/'frozen-replay.json')
    preflight = j(REVIEW/'preflight.json')['workbooks']
    tests = j(REVIEW/'定向复算/results.json')
    published = j(REVIEW/'归因.json')
    q09 = j(REVIEW.parent/'现金拆项复核/gpt.json')
    assert len(official)==len(published)==len(preflight)==24
    assert q09['official_score']==official['Q09-gpt']['score'] and q09['offline_reward']==1
    tests['Q09-gpt'] = {'reviewed_points':q09['offline_score'],'reviewed_reward':q09['offline_reward']}
    entire = {}
    for key, s in sorted(official.items()):
        offline = tests.get(key,{})
        n, model = key.split('-')
        raw = REVIEW/'回执'/key/'scorecard.json'
        details = Path(preflight[key]['book'])
        assert details.is_file()
        entire[key] = (int(n[1:]),model,s['score'],s['reward'],offline.get('reviewed_points',s['score']),
                       offline.get('reviewed_reward',s['reward']),published[key],str(raw.relative_to(REVIEW)))
    gains=[key for key,row in entire.items() if row[4]!=row[2]]
    flips=[key for key,row in entire.items() if row[3]!=row[5]]
    assert flips==['Q09-ds','Q09-gpt'] and sum(x[3]==0 for x in entire.values())==22
    with (REVIEW/'逐卷结果.csv').open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.writer(out)
        writer.writerow(['题号','模型','正式诊断分','正式reward','离线复核分','离线reward','归因','复算回执'])
        writer.writerows(entire.values())
    lines = ['# 正式主集 12 题 · 原卷离线复核','',
        '对 22 份未通过答卷与两份已通过原卷全部重算，24 份均复现投放时版本的原始分。原卷、题面以及现有 Harbor 回执按其投放版本封存。本报告的复核分来自有回执支持的出处、接口或口径修正，输入纠错副本只用于定位传播，不计进原卷成绩。','',
        f'{len(gains)} 份的诊断分得到修正，只有 Q09 的两份从不通过改为通过。DeepSeek 的主集通过由 2/12 变为 3/12，GPT 由 0/12 变为 1/12。两家在重做的正式六题上，复核均为 1/6。','',
        '## 逐题','',
        '| 题目 | DeepSeek V4 Pro 原分 → 复核分 | GPT-5.6 Sol 原分 → 复核分 |','|---|---|---|']
    for i,title in enumerate(NAMES,1):
        cells=[]
        for m in ('ds','gpt'):
            key=f'Q{i:02}-{m}'
            _,_,before,_,after,passed,_,raw=entire[key]
            score=f'{before:g}' if before==after else f'{before:g} → {after:g}'
            cells.append(f'{score} · {"通过" if passed else "未通过"} [回执]({raw})')
        lines.append(f'| Q{i:02} {title} | '+ ' | '.join(cells)+' |')
    lines+=['','## 每份表的归因','']
    for i,title in enumerate(NAMES,1):
        lines += [f'### Q{i:02} {title}', '']
        for model,label in [('ds','DeepSeek'),('gpt','GPT')]:
            key=f'Q{i:02}-{model}'
            *_, note, raw=entire[key]
            href=f'[原规则复算]({raw})'
            if key=='Q09-gpt':
                href+=' · [拆项复算](../现金拆项复核/gpt.json)'
            elif key in tests:
                href+=f' · [定向复算](定向复算/{key}/result.json)'
            lines.append(f'- **{label}** {note}{href}')
        lines.append('')
    lines += ['## 复现与口径','',
       '冻结规则重算使用原评分镜像及禁用网络的 LibreOffice。Q05 原镜像 ID 已不存在，用原基础镜像挂载哈希匹配的发布版评分文件，两个分数与已有回执一致。Q12 使用此前同口径的 Intel–Altera 离线评分契约。[全量预检](preflight.json) · [定向预检](定向复算/preflight.json) · [CSV](逐卷结果.csv)',
       '',
       'Q09 复核接受实际答卷分别采用的两种首年销量解释。Q10 补助历史年度和维护投入时点需要在未来发布版明确，当前仅恢复已用独立现金扰动验证的事实分。Q01、Q08、Q11 的 GPT 答卷证明一个错误股数可同时影响估值和多个干预项，应按一次上游错误归因。']
    (REVIEW/'逐题复核.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    render()
