"""Build reported observations from frozen trial receipts and an inspected formula."""
import json
from pathlib import Path
from openpyxl import load_workbook
from summary import ROOT

def read(p):
    return json.loads(p.read_text())

def findings():
    records={r['n']:r for r in read(ROOT/'comparison.json') if r['model']=='ds'}
    b=read(ROOT/'base-nine.json')
    def data(n):
        r=records[n];card=read(ROOT/r['regraded_path'])
        return card,card['observed']['base'],card['expected']['base']
    c7,o7,g7=data(7);c9,o9,g9=data(9);c11,o11,g11=data(11)
    nine=next(r['correct_baseline_outputs'] for r in b if r['n']==7 and r['model']=='ds')
    obs=c9['observed']
    def change(s,k):return obs[s][k]-o9[k]
    replay=read(ROOT/'误判复核/results.json')
    points=[replay[v]['ds']['total'] for v in ('original','column','column_and_alias')]
    assert all(replay[v]['negative']['reward']==0 for v in replay)
    wbpath=Path(records[11]['trial'])/'artifacts/app/output.xlsx'
    w=load_workbook(ROOT/wbpath,read_only=True)
    assert w['Out']['B7'].value=='=SUM(Workings!B18:F18)' and str(w['Workings']['G18'].value).startswith('=')
    assert nine==9 and all(abs(o7[k]-g7[k])>.01 for k in ('B14','C14'))
    assert c9['checks']['business0'][2]==5 and c9['checks']['business1'][2]==5
    return f"""## 我们在原始答卷中观察到什么

以下三条来自 v1 的真实模型输出与干预回执。每条定位到一份 DeepSeek 答卷；对照表与后续离线重评仅用于核查归因。

| 观察 | 实际观测 | 团队可据此采取的动作 |
|---|---|---|
| **Q07 · 基准估值正确，专项现金调整仍可出错。** | 六期 FCFF、EV、股权价值、每股价值合计 {nine}/9 正确。前两年专项现金调整分别填 {o7['B14']:,.4f}、{o7['C14']:,.4f} 百万美元，金标为 {g7['B14']:,.3f}、+{g7['C14']:,.3f}。[评分回执]({records[7]['regraded_path']}) | 保留制作付款、摊销和专项现金调整三项。对相同基准结果，分别移动付款与摊销时点，核对 EBIT 和 FCFF。 |
| **Q09 · 业务响应通过，审计接口仍会失效。** | 改内部转移价，首年分部收入变动 +{change('business0','B15'):,.2f} 百万美元，集团 EV 变动 {change('business0','B7'):.2f}；改外部价格，集团 EV 变动 +{change('business1','B7'):,.2f} 百万美元。只修出处定位，同一份表的分数依次为 {points[0]:g}、{points[1]:g}、{points[2]:g}；业务错表始终未通过。[干预回执]({records[9]['regraded_path']}) · [同表重评](误判复核/results.json) | 对 Agent 反馈来源列填写问题；给验证器补同一事实的等价出处。该卷的两个价格干预都支持其业务处理。 |
| **Q11 · 同一次估值失败包含两个独立错误。** | 两期 FCFF 比金标多 {o11['B5']-g11['B5']:,.0f}、{o11['C5']-g11['C5']:,.0f} 百万美元，对应漏付的重组款。EV 只求和 B18:F18，遗漏已算在 G18 的终值现值；提交 EV 为 {o11['B7']:,.2f}，金标 {g11['B7']:,.2f} 百万美元。[原始工作簿]({wbpath.as_posix()}) | 单独移动结清年度，检验应付现金排程；另固定六期 FCFF，只复验终值汇总。两次复验对应不同训练样本。 |

在全部 24 份 v1 答卷中，{sum(r['correct_baseline_outputs']==9 for r in b)} 份九项基准值全对；各模型每题只有一次提交。以上三例说明诊断检查能辨认的故障类型，发生频率和模型稳定排序需要独立重复试次。
"""

def update():
    p=ROOT/'README.md'
    text=p.read_text()
    a=text.index('## 我们在原始答卷中观察到什么');b=text.index('**两套结果。**',a)
    p.write_text(text[:a]+findings()+'\n'+text[b:])
if __name__=='__main__':update()
