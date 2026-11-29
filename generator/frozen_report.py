"""Collect immutable Harbor receipts, keeping original scores and offline replay distinct."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FO = ROOT/'冻结实测'
def read(p):
    return json.loads(p.read_text())
def checksum(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def collect():
    lock=read(FO/'preflight.json')
    rows=[]
    revision={}
    primary={}
    for job, cfg in lock['jobs'].items():
        name, model=cfg['name'],cfg['role']
        paths=list((ROOT/'runs'/job).glob('*/result.json'))
        if not paths:continue
        assert len(paths)==1
        path=paths[0]; result=read(path)
        assert result['task_checksum']==lock['checksums'][name]
        trial=path.parent
        card=trial/'verifier/scorecard.json'
        book=trial/'artifacts/app/output.xlsx'
        traj=trial/'agent/trajectory.json'
        score=read(card) if card.is_file() else {}
        reward=(result.get('verifier_result') or {}).get('rewards',{}).get('reward')
        if 'reward' in score:assert reward==score['reward']
        diagnostic=(sum(score['checks'].values()) if cfg['family']=='revision' and 'checks' in score else score.get('total'))
        exception=(result.get('exception_info') or {}).get('exception_type')
        data=dict(model=model,task=name,job=job,reward=reward,diagnostic=diagnostic,submitted=book.is_file(),
                  exception=exception,reason=score.get('reason'),checks=score.get('checks'),axes=score.get('axes'),
                  inputs=score.get('changed_inputs'),receipt=str(trial.relative_to(ROOT)),files={
                    str(p.relative_to(trial)):checksum(p) for p in (book,traj,path,card,trial/'lock.json') if p.is_file()})
        rows.append(data)
        (revision if cfg['family']=='revision' else primary)[job]=data
    for path,data in [(FO/'results.json',rows),(ROOT/'证据更新实验/frontier-results.json',revision),(ROOT/'release-v3/frontier-3-4-6-8-9-10.json',primary)]:
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return rows

def render(rows):
    lines=['# 冻结题包单次实测','',f'已取得 {len(rows)}/24 份试次回执。每题每模型一次。主集六道更新题从空白工作簿开始，Disney 补充集六题编辑同一份已批准模型。两项通过率独立统计。完整十项检查、五项分数、工作簿及轨迹指纹见 [results.json](results.json)，投放前配置和文件指纹见 [preflight.json](preflight.json)。后续如修订评分，在保留原始回执的前提下，对同一指纹的提交另存离线复核结果。','']
    def cell(r):
        if not r:return '待回执'
        if r['exception']:return '运行异常 '+r['exception']+('，已交表' if r['submitted'] else '，无表')
        if r['diagnostic'] is None:return ('未能诊断' if r['submitted'] else '未交表')+f"（reward {r['reward']}）"
        return f"{r['diagnostic']:g}（reward {r['reward']:g}）"
    for fam,title in [('v3','主集六道更新题 · 诊断分 / 100'),('revision','Disney 修订任务 · 通过检查项数 / 10')]:
        family=[r for r in rows if r['job'].startswith(fam+'-')]
        lines.extend(['## '+title,'','| 任务 | DeepSeek V4 Pro | GPT-5.6 Sol |','|---|---:|---:|'])
        index={(r['task'],r['model']):r for r in family}
        for name in sorted(p.name for p in (FO/'tasks'/fam).iterdir()):
            lines.append('| '+' | '.join([name]+[cell(index.get((name,m))) for m in ('ds','gpt')])+' |')
        lines.append('')
        for model in ('ds','gpt'):
            group=[r for r in family if r['model']==model]
            passed=sum(r['reward']==1 and not r['exception'] for r in group)
            lines.append(f"- {model} · 已回执 {len(group)}/6，严格通过 {passed}，有 Excel {sum(r['submitted'] for r in group)} 份，含运行异常 {sum(bool(r['exception']) for r in group)} 份。")
        lines.append('')
    old=list(csv.DictReader((ROOT/'release-v3/旧卷离线复核.csv').read_text(encoding='utf-8-sig').splitlines()))
    primary=[r for r in rows if r['job'].startswith('v3-')]
    if len(primary)==12:
        lines+=['## 当前主集十二题','','每模型含六份本次新答卷、五份同题面旧卷的 v3 离线回放和一份沿用的 Intel 第 12 题正式记录。可按来源拆分，跨题诊断分未校准。','']
        for model in ('ds','gpt'):
            hist=[r for r in old if r['模型']==model and r['可比性']=='可沿用旧答卷']
            assert len(hist)==6
            valid=sum(float(r['v3验收旧卷奖励'])==1 for r in hist)
            fresh=sum(r['model']==model and r['reward']==1 and not r['exception'] for r in primary)
            lines.append(f"- {model} · 主集严格通过 {valid+fresh}/12，其中新提交通过 {fresh}/6，沿用答卷通过 {valid}/6。")
        lines.append('')
    if primary:
        lines+=['## 主集新版答卷的五项诊断','','| 题目 | 模型 | 取数和证据 /20 | 假设或政策 /15 | 条件计算 /35 | 结果 /15 | 可编辑与联动 /15 |','|---|---|---:|---:|---:|---:|---:|']
        for r in primary:
            ax=r['axes'] or {}
            vals=['—' if k not in ax else f"{ax[k]:g}" for k in ['facts','assumptions','conditional','outcomes','editable']]
            lines.append('| ['+r['task']+'](../'+r['receipt']+'/result.json) | '+r['model']+' | '+' | '.join(vals)+' |')
        lines.append('')
    leases=[r for r in primary if r['task']=='q03-ms24' and r['checks']]
    if len(leases)==2:
        lines+=['### Q03 的股权桥可以独立检验','']
        for r in leases:
            card=read(ROOT/r['receipt']/'verifier/scorecard.json')
            base=card['observed']['base']; expected=card['expected']['base']
            bridge0=base['B8']-base['B7']; bridge1=expected['B8']-expected['B7']
            lines.append(f"- {r['model']} · 从股权价值减去企业价值，原表隐含桥接净额 {bridge0:,.0f} 百万美元，参考为 {bridge1:,.0f} 百万美元，差额 {bridge0-bridge1:,.0f} 百万美元。[评分回执](../{r['receipt']}/verifier/scorecard.json)")
        lines+=['','披露的已起租融资租赁负债为 27,145 百万美元。将股权桥单独核对，可以识别相同首年 FCFF 背后的独立误差。','']
    intel=next((r for r in primary if r['job']=='v3-gpt-q09-int25'),None)
    cash_review = '可对封存原卷分别扰动两个分项来检查现金联动。'
    if (FO/'现金拆项复核/gpt.json').is_file() and read(FO/'现金拆项复核/gpt.json')['offline_reward']==1:
        cash_review = '离线复评已分别扰动两个分项，两次均匹配全部 33 个输出，离线成绩为 100/100。[离线复核](排名与评分复核.md)'
    if intel and intel['diagnostic']==94 and intel['axes']['outcomes']==15:
        lines+=['### Q09 的 6 分扣在何处','', 'GPT 的 Inputs!B5:B6 把现金及等价物 14,265 与短期投资 23,151 分别登记并映射到年报，两数之和恰为现金类资产金标 37,416 百万美元。条件计算 35/35，基准估值 15/15。验证器要求绑定到一个可单独扰动的合计输入，未认出这两个分项，现金依据和取值各扣 2 分，相关联动再扣 2 分。94/100 是正式成绩；现有证据支持将这 6 分归因于建模接口与验收表示不一致。' + cash_review + '[原始 Excel](../'+intel['receipt']+'/artifacts/app/output.xlsx) · [评分回执](../'+intel['receipt']+'/verifier/scorecard.json)','']
    lines+=['## Disney 配对观测','','A 提供调整指令，B 需要自己从材料判断。通过数只说明每份表触发的验收结果。每事件每臂一个样本。','']
    examples={r['job']:r for r in rows}
    case=examples.get('revision-ds-dis-rev-01-a')
    if case and [k for k,v in (case['checks'] or {}).items() if not v]==['decision']:
        lines.append('第一组 A 卷，DeepSeek 在 Revision!B2 填 UPDATE，B5 却准确说明了 P10 减少、P05 增加同样的 1,078 间夜，且全年总量固定。它实际改对了两个月，DCF 和改值联动也通过。严格失败定位在题面要求的 REPHASE 分类码，金融含义已体现在表和说明里。[原表](../'+case['receipt']+'/artifacts/app/output.xlsx)')
        lines.append('')
    case=examples.get('revision-ds-dis-rev-03-a')
    if case and [k for k,v in (case['checks'] or {}).items() if not v]==['evidence_ids']:
        lines.append('第三组 A 卷，DeepSeek 保留国内转化率并指出所缺证据。Revision!B3 另列了已撤回文件 R9846，B5 也说明这份文件已撤回。验收契约只接受决定性新增信号 R1350。此处失分说明凭证清单过宽；原卷没有将撤回文件当作改估值的依据。[原表](../'+case['receipt']+'/artifacts/app/output.xlsx)')
        lines.append('')
    gpt=examples.get('revision-gpt-dis-rev-03-a')
    if gpt and [k for k,v in (gpt['checks'] or {}).items() if not v]==['evidence_ids']:
        lines.append('GPT 在同一张 A 卷也填了 R1350、R9846，另在 B5 写明撤回稿“不构成有效工程签发”。两份答卷均正确保留基准，严格挂分落在引用集合的精确匹配。[GPT 原表](../'+gpt['receipt']+'/artifacts/app/output.xlsx)')
        lines.append('')
    gpt_b=examples.get('revision-gpt-dis-rev-03-b')
    if gpt_b and set(k for k,v in (gpt_b['checks'] or {}).items() if not v)=={'evidence_ids','evidence_limit'}:
        lines.append('第三组 B 卷，GPT 在 B5 已区分国际询单与国内转化，但 B4 选了撤回稿对应的 ENGINEERING_SIGNOFF。按本题契约，应登记能验证国内同季直销转化率的证据。失分定位到待查事项的选择与登记，工作簿实际保留基准并通过联动。[GPT 原表](../'+gpt_b['receipt']+'/artifacts/app/output.xlsx)')
        lines.append('')
    for r in rows:
        if r['job'].startswith('revision'):
            failures=', '.join(k for k,v in (r['checks'] or {}).items() if not v)
            lines.append(f"- {r['task']} · {r['model']} · {failures or ('十项均通过' if r['checks'] else (r['exception'] or r['reason'] or '无分项回执'))}。[试次记录](../{r['receipt']}/result.json)")
    lines+=['','原版成绩及此前误判复核仍按各自版本保存。主集 01、02、05、07、11 可采用 v3 对已有表的离线成绩，12 采用存档记录。[逐卷来源](../release-v3/旧卷离线复核.csv)']
    (FO/'实测结果.md').write_text('\n'.join(lines)+'\n')
def publish(rows):
    if len(rows)!=24:return
    assert len({r['job'] for r in rows})==24
    blocks=[]
    for prefix,title in [('v3-','主集六道改动题'),('revision-','Disney 六份修订卷')]:
        rates=[sum(r['job'].startswith(prefix) and r['model']==m and r['reward']==1 and not r['exception'] for r in rows) for m in ('ds','gpt')]
        blocks.append(f'{title}严格通过分别为 {rates[0]}/6 和 {rates[1]}/6')
    note='**本次冻结实测。** DeepSeek V4 Pro 与 GPT-5.6 Sol 各在十二份同版题面上作答一次。'+ '。'.join(blocks)+'。逐题成绩、每份表的分项检查及原始答卷见[本轮结果](冻结实测/实测结果.md)。'
    p=ROOT/'README.md';text=p.read_text()
    if '**本次冻结实测。**' in text:
        text='\n'.join(note if line.startswith('**本次冻结实测。**') else line for line in text.split('\n'))
    else:
        text=text.replace('## 我们在原始答卷中观察到什么',note+'\n\n## 我们在原始答卷中观察到什么',1)
    p.write_text(text)
if __name__=='__main__':
    rows=collect()
    render(rows)
    publish(rows)
