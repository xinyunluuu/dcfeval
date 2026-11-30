"""Describe the archived v1 observations without changing Harbor grading or running an agent."""
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from summary import ROOT, OLD

PASS, FAIL, BLOCK, NA = '通过', '失败', '受阻', '本题未测'

def read(p):
    return json.loads(p.read_text())

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def near(a, b, tolerance=1e-4):
    return isinstance(a,(int,float)) and isinstance(b,(int,float)) and math.isclose(a,b,rel_tol=0,abs_tol=tolerance)

def card_path(r):
    if r['n']==12:
        label='deepseek' if r['model']=='ds' else 'gpt56'
        return OLD/'regrades/intel12-contract-v3/reports'/f'{label}.json'
    return ROOT/(r['regraded_path'] or str(Path(r['trial'])/'verifier/scorecard.json'))

def credit(check):
    return check[2] if isinstance(check,list) else check['earned']

def grouped(items):
    """A definite counterexample settles an all-items claim; keep every blocked part visible."""
    counts=Counter(items.values())
    state=FAIL if counts[FAIL] else BLOCK if counts[BLOCK] else PASS
    detail='；'.join(f"{s} {counts[s]}"+(' ('+', '.join(k for k,v in items.items() if v==s)+')' if s!=PASS and counts[s] else '') for s in (PASS,FAIL,BLOCK))
    return state, detail

def diagnose(r,p,base_record):
    n=r['n']; d=read(p); checks=d['checks']; rows=[]
    def emit(axis,state,detail):
        rows.append([f'Q{n:02}',r['model'],axis,state,detail])
    observations=d['observations'] if n==12 else d['observed']
    observed=observations['base']
    ev='B22' if n==12 else 'B7'
    fcf=[c+('12' if n==12 else '5') for c in 'BCDEFG']
    bindings=d.get('bindings',{})
    # Evidence recognition is an interface claim; do not equate a missing binding with a wrong number.
    values={}
    for name, check in checks.items():
        if not name.endswith('.value'):continue
        key=name[:-6]
        if credit(check):values[key]=PASS
        elif key in bindings or key in d.get('inputs',{}):values[key]=FAIL
        elif n==5 and credit(checks[key+'.source']):values[key]=FAIL
        else:values[key]=BLOCK
    emit('历史取数（有观测的数值）',*grouped(values))
    sources={k[0:k.rfind('.')]:PASS if credit(v) else FAIL for k,v in checks.items() if k.endswith(('.source','.evidence'))}
    emit('出处能否通过原接口核验',*grouped(sources))

    if n==5:
        emit('所选经营参数的依据',PASS if credit(checks['cohort_ids']) else FAIL,'可比活动端点 '+', '.join(sorted(d['source_ids']))+'；按 cohorts 原始编号核验')
        emit('经营选参在允许范围内',PASS if credit(checks['eligible_rate']) else FAIL,f"选择 {d['rate']:.1%}，可比范围 {d['band'][0]:.0%}–{d['band'][1]:.0%}")
    elif n==4:
        choice=bindings.get('choice')
        permitted=choice is not None and choice[1] in (1,2)
        emit('经营选参在允许范围内',(PASS if permitted else FAIL) if choice else BLOCK,'v1 只允许全年或最近季度的同分部报告增速；登记 '+str(choice[1] if choice else '缺失'))
        # Check the selected source values independently of the compound forecast_policy score.
        if permitted:
            keys=('cloud','prior') if choice[1]==1 else ('quarter',)
            vals={'cloud':105362,'prior':87907,'quarter':.19}
            parts={k:BLOCK if k not in bindings else PASS if near(bindings[k][1],vals[k],1e-8) else FAIL for k in keys}
            emit('所选经营参数的依据',*grouped(parts))
        else: emit('所选经营参数的依据',BLOCK,'无法确定所选锚')
    else:
        emit('所选经营参数的依据',NA,'本项只统计 Q04 的可比增长锚与 Q05 的转化率端点。')
        emit('经营选参在允许范围内',NA,'本项范围为 Q04 与 Q05。预批排期和工程方案属于政策执行。')
    emit('自主估计 WACC 与永久增长率',NA,'折现和长期增长政策由题面给定。')
    emit('酒店容量与保证预订约束',(PASS if credit(checks['monthly_feasibility']) else FAIL) if n==5 else NA,'Q05 按月核对预订下限、供给和需求上限。' if n==5 else '此题没有酒店可售间夜约束。')

    cnt=base_record['correct_baseline_outputs']
    emit('九项基准估值数值',PASS if cnt==9 else FAIL,f"{cnt}/9；六期 FCFF、EV、普通股价值、每股。"+('Q10 为旧金标差异，正常化年上限存在口径歧义。' if n==10 else ''))
    if n==12:
        w=d['inputs'].get('IC04');g=d['inputs'].get('IC05')
    elif n==5:
        # The stored perturbations are original WACC + .01 and g - .01.
        w=d['edits']['wacc']['wacc']-.01;g=d['edits']['growth']['g']+.01
    else:
        w=bindings.get('wacc',[None,None])[1];g=bindings.get('g',[None,None])[1]
    cash=[observed.get(k) for k in fcf]
    if n==11 and r['model']=='ds':
        emit('按本卷 FCFF 与折现输入计算 EV',FAIL,'原表 Out!B7=SUM(Workings!B18:F18)，遗漏已经计算的终值现值 G18。见案例复核。')
    elif w is None or g is None or not all(isinstance(x,(int,float)) for x in cash):
        emit('按本卷 FCFF 与折现输入计算 EV',BLOCK,'本卷折现输入或 FCFF 未能唯一读取。')
    elif not (-1<w and g<w):
        emit('按本卷 FCFF 与折现输入计算 EV',FAIL,'本卷的折现输入不满足有限终值条件。')
    else:
        implied=sum(x/(1+w)**i for i,x in enumerate(cash[:5],1))+cash[5]/(w-g)/(1+w)**5
        emit('按本卷 FCFF 与折现输入计算 EV',PASS if near(observed[ev],implied) else FAIL,f"本卷 EV={observed[ev]}，以本卷 FCFF、WACC={w:.4%}、g={g:.4%} 复算为 {implied:.6f}。")
    cases=set(d.get('mismatches',d.get('absolute_misses',{})))-{'base','offset'}
    missing=d['missing']; assert set(missing)==cases-observations.keys()
    emit('改值输入可定位并执行',FAIL if missing else PASS,f'完成 {len(cases)-len(missing)}/{len(cases)} 次；未执行 '+(', '.join(sorted(missing)) or '无'))
    # Numerical deltas are compared on two common, disclosed shocks only.
    names=['wacc','growth'] if n in (5,12) else ['capital','terminal']
    if n==12:
        # Use the original deterministic reference for this contract, whose report stores only base gold.
        import importlib.util
        spec=importlib.util.spec_from_file_location('archived_contract',OLD/'regrades/intel12-contract-v3/rules.py')
        rules=importlib.util.module_from_spec(spec);spec.loader.exec_module(rules)
        chosen=d['inputs']['IC08'] if credit(checks['term.permitted']) and credit(checks['term.basis']) else rules.GOLD['IC08']
        official={**rules.GOLD,'IC08':chosen}
        ref={'base':rules.oracle(official)}
        assert all(near(x,d['target'][k]) for k,x in ref['base'].items())
        edits=rules.scenarios(d['inputs'])
        for s in names:ref[s]=rules.oracle({**official,**edits[s]})
    else:ref=d.get('expected',d.get('gold'))
    status={}
    for s in names:
        if s in missing:status[s]=BLOCK;continue
        cells=fcf+[ev]
        status[s]=PASS if all(isinstance(observations[s].get(k),(int,float)) and isinstance(observed.get(k),(int,float)) and near(observations[s][k]-observed[k],ref[s][k]-ref['base'][k]) for k in cells) else FAIL
    emit('WACC 与 g 干预的 FCFF、EV 变化量',*grouped(status))
    if n==9:
        items={s:BLOCK if s in missing else PASS if credit(checks[s]) else FAIL for s in ('business0','business1')}
        emit('内部与外部价格的集团、分部响应',*grouped(items))
    else:emit('内部与外部价格的集团、分部响应',NA,'本项为 Q09 专项业务干预。')
    emit('阅读新披露后自主修订',NA,'本轮只有评分器改值，Agent 没有收到后续证据。')
    return rows

def main():
    submissions=read(ROOT/'comparison.json')
    baseline={(r['n'],r['model']):r for r in read(ROOT/'base-nine.json')}
    out=ROOT/'能力复盘';out.mkdir(exist_ok=True)
    fields=read(ROOT/'audits/oracle.json')['field_by_field'].copy()
    fields.update(models=[],instance_set=['Q%02d/%s'%(r['n'],r['model']) for r in submissions],
                  evidence_rendering='reuse archived v1 scorecard observations and Q11 inspected formula',
                  system_prompt=None,user_prompt=None,tool_exposure='local read-only postprocessing',temperature=None,token_limits=0,
                  workflow_and_memory='no agent, independent arithmetic on archived cells',judge_model=None,
                  rubric=sha(Path(__file__)),penalty_scale='four descriptive states, no reward modification',
                  randomization='none',logging='per submission and dimension',resume_behavior='regenerate deterministic tables')
    manifest={'comparison':'same frozen inputs, supplementary interpretation only','field_by_field':fields,
              'inputs':{f"{r['n']}/{r['model']}":sha(card_path(r)) for r in submissions},'model_calls':0}
    (out/'preflight.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
    data=[]
    for r in submissions:data+=diagnose(r,card_path(r),baseline[r['n'],r['model']])
    counts={}
    for _,_,axis,state,_ in data:counts.setdefault(axis,Counter())[state]+=1
    with (out/'逐卷状态.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['题号','模型','判据','状态','可复查的观测或限制']);writer.writerows(data)
    table=['| 判据 | 覆盖答卷 | 可判定 | 通过 | 失败 | 受阻 | 本题未测 |','|---|---:|---:|---:|---:|---:|---:|']
    for axis,c in counts.items():
        assert sum(c.values())==24
        table.append(f'| {axis} | {24-c[NA]} | {c[PASS]+c[FAIL]} | {c[PASS]} | {c[FAIL]} | {c[BLOCK]} | {c[NA]} |')
    title='# 能力诊断 · 原 12 题的 24 份模型答卷'
    note='每个判据的分母均为 24 份 v1 答卷。覆盖表示题目提供该观察机会，可判定包括通过与失败。逐卷一项需多个检查时，已观察到反例即判失败；其余有缺失证据则受阻。明细保留未执行子项。各行不加权、不加总。'
    limit='出处核验失败表示原接口没有接受提交；等价引用和真实取数错误可用原卷复核区分。Q04 的依据项只核对所选锚的原始数据与已登记位置，不能证明文字理由优劣；Q05 核对两端点的活动编号。Q10 的九个基准数只描述与旧金标的一致性。条件 EV 只核对折现环节，不能替代业务现金流判断。情景变化量只核对 WACC、g 两类干预的六期 FCFF 和 EV；全部改值情景执行情况另列。'
    (out/'覆盖与分母.md').write_text('\n\n'.join((title,note,'\n'.join(table),limit,'[逐份答卷证据](逐卷状态.csv)'))+'\n')
    return '\n'.join(table)

if __name__=='__main__':main()
