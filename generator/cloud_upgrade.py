"""Generate the evidence, editable operating assumptions and conditional DCF for Q04."""
import csv
import json
from pathlib import Path
from random import Random

def write_csv(path, rows):
    with path.open('w', newline='') as f:
        csv.writer(f).writerows(rows)

def configure(task, seed):
    p=task/'tests/truth.json'
    d=json.loads(p.read_text())
    rng=Random(f'cloud-orders:{seed}')
    demand=rng.randrange(900,1200,10)
    verified=round(demand*rng.uniform(.70,.82))
    cloud=d['facts']['cloud']['num']
    headroom=round(cloud*rng.uniform(.185,.23))
    annual=cloud/d['facts']['prior']['num']-1
    quarter=d['facts']['quarter']['num']*d['facts']['quarter']['scale']
    retention=verified/demand
    assert .07 < min(annual,quarter)*retention < max(annual,quarter)*retention < headroom/cloud
    for key in ('choice','hair','limit'):
        del d['ic'][key],d['labels'][key]
    fields={'weight':(1,'全年分部报告增速的权重'),'booked':(verified,'核实转单的历史可比增量'),
            'leads':(demand,'对应可比增量需求'),'headroom':(headroom,'可交付新增销售额，百万美元')}
    for key,(v,label) in fields.items():
        d['ic'][key]=v
        d['labels'][key]=label
    d['choice']='weight'
    d['continuous_anchor']=True
    d['support_refs']={'1':['MS24:L2850','MS24:L2851','MS24:L7579'],'0':['MSQ4:L108']}
    d['operating_policy']=[k for k in d['operating_policy'] if k not in ('hair','limit')]+['booked','leads','headroom']
    d['nodes']=[[k,('(cloud*(1+MIN(headroom/cloud,(booked/leads)*(weight*(cloud/prior-1)+(1-weight)*quarter))))' if k=='cloudrev1' else expr)] for k,expr in d['nodes']]
    d['probes']=[['headroom',round(cloud*.07)-headroom],['booked',round(demand*.06)]]
    materials=task/'environment/materials'
    write_csv(materials/'投委会预算.csv',[['编号','数值','口径']]+[[k,('自行选择' if k=='weight' else v),d['labels'][k]] for k,v in d['ic'].items() if k not in ('booked','leads','headroom')])
    write_csv(materials/'订单复盘.csv',[['业务','范围','期间','增量需求','核实转为订单','货币口径'],
              ['Intelligent Cloud','全分部','FY24',demand,verified,'报告币'],
              ['Azure and other cloud services','子业务','FY24',demand+120,verified+105,'报告币'],
              ['Intelligent Cloud','全分部','FY23',demand-170,verified-120,'报告币']])
    write_csv(materials/'工程预算.csv',[['适用业务','年度','增量可交付销售额（百万美元）'],
              ['Intelligent Cloud','FY25',headroom],['Intelligent Cloud','FY26',headroom+1800]])
    prompt=task/'instruction.md'
    text=prompt.read_text()
    start=text.index('本预算沿用');end=text.index('\n\n',start)
    text=text[:start]+'''本预算沿用 FY24 Intelligent Cloud 原分部及报告币口径。请推导 FY25 可兑现的分部收入增速，并从该收入接入集团 DCF。模拟投委会要求依据同一分部全年和年末最近季度的已实现同比表现，可单用其一或取凸组合。全年用两期金额全精度计算；将采用全年路径的权重登记为 weight（0 到 1），说明选择的期间、经营理由，并在 Map 的 D 列登记所用财报的“文档:L行号”。历史增长锚先按同范围、同币种、最近完整财年的模拟订单复盘折算为增量订单增速，再受本期工程预算的美元新增销售额约束。请自行匹配台账范围。Map 分别登记纳入的增量需求 leads、已转单量 booked 和工程金额 headroom 三项可编辑原始数。以后各显性年度按 cloud_g 滚动已兑现基数。''' + text[end:]
    prompt.write_text(text)
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    return dict(seed=seed,annual=annual,quarter=quarter,retention=retention,capacity=headroom/cloud,
                minimum=quarter*retention,maximum=annual*retention,headroom=headroom,booked=verified,leads=demand)
