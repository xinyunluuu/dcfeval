from pathlib import Path
import json,statistics
from summary import ROOT,rows,NAMES
from diagnose import main as diagnose
from baseline import observations
def fmt(x):return '未评分' if x is None else f'{x:g}'
def research_section():
 text=(ROOT/'README.md').read_text()
 start=text.index('## 我们在原始答卷中观察到什么')
 end=text.index('**已落地的证据更新补充集。**',start)
 coverage=(ROOT/'能力复盘/覆盖与分母.md').read_text().splitlines()
 return '当前冻结版本的新版答卷及补充题单次实测见[独立结果表](冻结实测/实测结果.md)。\n\n'+text[start:end].strip()+'\n\n## 各能力的覆盖与可判定样本\n\n'+'\n'.join(x for x in coverage if x.startswith('|'))
def report():
 rows0=rows();idx={(r['model'],r['n']):r for r in rows0};ev=diagnose();lines=['# 三家公司 DCF · 实测结果','',
 '下列主表按实际投放的 v1 题面记录。两家各单次从空白工作区建表，第 12 题复用存档试次。原始及格式等价复核结果并列保留。','',
 *research_section().splitlines(),'','## 严格交付成绩','', '| 题 | 任务 | DeepSeek 分／通过 | GPT-5.6 Sol 分／通过 |','|---:|---|---:|---:|']
 if (ROOT/'release-v4.1/oracle-receipts.json').is_file():
  lines[4:4]=['[当前交付 v4.1 与题意标记](release-v4.1/版本说明.md) · [v3 原卷自动复评，同表对照原分](release-v3.1/原卷回归.csv) · [v3 原始严格成绩](冻结实测/实测结果.md)','']
 if (ROOT/'release-v4.1/frontier/实测结果.md').is_file():
  lines[2:2]=['## v4.1 最终题集结果','',
              'Q04、Q10 已用新版题面实测。最终逐题成绩采用两道新版试次的回执和十道同题面存档卷的复评。'
              '[新版实测和总表](release-v4.1/frontier/实测结果.md) · [最终逐题 CSV](release-v4.1/frontier/逐题成绩.csv)','',
              '## 初始投放结果','']
 review=ROOT/'release-v4.2/复评报告.md'
 if review.is_file():
  table=[line.replace('(../runs/','(runs/').replace('(replay/','(release-v4.2/replay/')
         for line in review.read_text().splitlines() if line.startswith('|')]
  lines[2:2]=['## v4.2 正式成绩与原卷复核','',
              '正式分来自 v4.1 实际投放。复核在同一份原 Excel 上应用已核实的等价编号与展示口径。'
              'Q10 新版材料写明 FY2025 补助公式，金标基数沿用 769 百万美元。API 调用 0 次。','',*table,'',
              '[逐项复核说明](release-v4.2/复评报告.md) · [成绩 CSV](release-v4.2/正式与复核成绩.csv)','']
 aggregate=ROOT/'release-v4.2/12题成绩总表.md'
 if aggregate.is_file():
  body=[line.replace('(../','(').replace('(12题成绩总表.csv)','(release-v4.2/12题成绩总表.csv)')
        for line in aggregate.read_text().splitlines()[2:]]
  lines[2:2]=['## 12 道主集题成绩总表','',*body,'']
 for i,t in enumerate(NAMES,1):
  cells=[]
  for m in ('ds','gpt'):
   r=idx.get((m,i));cells.append('待完成' if r is None else fmt(r['score'])+' / '+('通过' if r['reward']==1 else '未通过' if r['reward']==0 else '无有效奖励'))
  lines.append(f'| {i:02} | {t} | '+' | '.join(cells)+' |')
 lines.extend(['','## 汇总',''])
 baseline=observations()
 for m in ('ds','gpt'):
  rs=[r for r in rows0 if r['model']==m];valid=[r for r in rs if r['reward'] is not None];scored=[r for r in rs if r['score'] is not None]
  if not valid:continue
  passed=sum(r['reward']==1 for r in valid);before=sum(r['original_reward']==1 for r in valid)
  avg=sum(r['score'] for r in scored)/len(scored)
  axes=[round(statistics.mean(r['axes'][i] for r in scored if r['axes']),2) for i in range(5)]
  label='DeepSeek V4 Pro' if m=='ds' else 'GPT-5.6 Sol'
  new=[r for r in valid if r['n']<12]
  new_pass=sum(r['reward']==1 for r in new)
  new_avg=sum(r['score'] for r in new)/len(new) if new else 0
  complete=[r for r in baseline if r['model']==m and r['correct_baseline_outputs'] is not None]
  nine=sum(r['correct_baseline_outputs']==9 for r in complete)
  lines.append(f"- {label} 计入 {len(valid)} 题，通过 {passed}（{passed/len(valid):.1%}），初版通过 {before}。诊断均分 {avg:.2f}，五维均分 {axes}（财报、经营假设、条件计算、最终估值、联动）。新题通过 {new_pass}/{len(new)}，新题均分 {new_avg:.2f}。采集到 Excel {sum(r['submitted'] for r in rs)} 份；在可核对九个估值输出基准数值的 {len(complete)} 题中，有 {nine} 题九项都对。")
 lines.extend(['','## 各题诊断与归因边界','','以下列出可复现的最早可观察数值差异；仅凭这些差异不能断言 Agent 的内部思路或所有后续差异都是独立错误。无法定位的输入与已执行失败的探针分别存档。',''])
 for d in ev:
  r=idx[d['model'],d['n']]
  if r['reward']==1:continue
  f=(d.get('first_observable') or [None])[0]
  det=(f"{f['cell']} 观测 {f['actual']}，条件金标 {f['expected']:.6f}" if f else d.get('evidence','基准主结果没有出现可辨数值偏差。'))
  if d['n']==10 and f and f['cell']=='Out!G15':det+='。题面未充分规定正常化年名义产能上限，此差异有口径歧义，详见 README 的 Q10 勘误'
  missing=d.get('unaddressable_probes',{})
  if missing:det+='；无法定位的干预有 '+', '.join(missing)
  lines.append(f"- {d['n']:02} / {d['model']}，{d['stage']}。{det}")
 lines.extend(['','## 记录','','逐题成绩.csv 保存每项分数、两个版本的奖励、是否交表和回合数；comparison.json 保存原始及复核试次路径。failure-evidence.json 保存基准数值差异、不可定位项和失分项目。原始轨迹见各试次 agent/trajectory.json。',''])
 (ROOT/'评测报告.md').write_text('\n'.join(lines))
if __name__=='__main__':report()
