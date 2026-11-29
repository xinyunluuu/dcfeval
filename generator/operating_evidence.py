"""Convert Q04 and Q10 from fixed operating proxies to auditable estimates."""

from pathlib import Path
from random import Random

from cloud_upgrade import write_csv
from reviewed_grader import oracle, project, value
from run_suite import j, save


def remove_inputs(spec, keys):
    for key in keys:
        spec['ic'].pop(key)
        spec['labels'].pop(key)
    spec['operating_policy'] = [key for key in spec['operating_policy'] if key not in keys]


def add_inputs(spec, source, entries, open_parameter=None):
    for key, amount, label in entries:
        spec['ic'][key] = amount
        spec['labels'][key] = label
        spec.setdefault('input_sources', {})[key] = source
        if key != open_parameter:
            spec['operating_policy'].append(key)


def replace_paragraph(text, prefix, replacement):
    start = text.index(prefix)
    end = text.index('\n\n', start)
    return text[:start] + replacement + text[end:]


def choice(spec, key, citations):
    spec['choice'] = key
    spec['bounded_choice'] = {'citations': citations}
    spec.pop('continuous_anchor', None)
    spec.pop('support_refs', None)
    spec['support'] = {}


def cloud(task, spec, seed, text):
    rng = Random(f'customer-evidence:{seed}')
    backlog = rng.randrange(88500, 92501, 100)
    renewals = rng.randrange(19200, 21801, 100)
    pipeline = rng.randrange(10400, 12401, 100)
    capacity = rng.randrange(123000, 125001, 100)
    low, high = rng.randrange(770, 811) / 1000, rng.randrange(865, 901) / 1000
    remove_inputs(spec, {'weight', 'booked', 'leads', 'headroom'})
    for name in ('prior', 'quarter'):
        del spec['facts'][name]
        points = spec['fpoints'].pop(name)
        spec['fpoints']['cloud'] += points
    add_inputs(spec, 'IC', [('renew_rate', low, '本次选用的续约金额保留率')], 'renew_rate')
    add_inputs(spec, 'OPS', [
        ('backlog_y1', backlog, '已签订单在 FY25 的可确认收入'),
        ('renewal_pool', renewals, 'FY25 内预计可确认的待续约金额，未含已签订单'),
        ('new_pipeline', pipeline, 'FY25 未签新客机会的可确认金额'),
        ('new_conversion', .45, '与新客机会同口径的已批准转单率'),
        ('cohort_a_due', 1000, '可比续约批次 A 原到期金额'),
        ('cohort_a_signed', round(1000*low), '可比续约批次 A 最终保留金额'),
        ('cohort_b_due', 1500, '可比续约批次 B 原到期金额'),
        ('cohort_b_signed', round(1500*high), '可比续约批次 B 最终保留金额'),
    ])
    add_inputs(spec, 'ENG', [('fy25_capacity', capacity, 'FY25 可交付分部收入总额')])
    choice(spec, 'renew_rate', ['OPS:R01', 'OPS:R02'])
    spec['probes'] = [
        ['backlog_y1', 1200], ['renewal_pool', -1600], ['fy25_capacity', backlog+8000-capacity],
    ]
    spec['nodes'][:0] = [
        ['choice_min', 'MIN(cohort_a_signed/cohort_a_due,cohort_b_signed/cohort_b_due)'],
        ['choice_max', 'MAX(cohort_a_signed/cohort_a_due,cohort_b_signed/cohort_b_due)'],
    ]
    spec['nodes'] = [[key, 'MIN(fy25_capacity,backlog_y1+renewal_pool*renew_rate+new_pipeline*new_conversion)' if key=='cloudrev1' else expr] for key,expr in spec['nodes']]
    rooms = task/'environment/materials'
    (rooms/'订单复盘.csv').unlink()
    write_csv(rooms/'经营台账.csv', [
        ['记录', '分部', '收入确认年度或历史期间', '业务口径', '输入编号', '金额或比率'],
        ['B01','Intelligent Cloud','FY25','已签未履约，当年可确认，含已签续约','backlog_y1',backlog],
        ['B02','Intelligent Cloud','FY26','已签未履约，下一年可确认','backlog_y2',backlog//3],
        ['B03','Azure and other cloud services','FY25','已签未履约，分部内子业务汇总','azure_backlog',backlog//2],
        ['R00','Intelligent Cloud','FY25','既有客户待续约，当年可确认，未纳入 B01','renewal_pool',renewals],
        ['P01','Intelligent Cloud','FY25','新客商机，当年可确认，与 B01、R00 互斥','new_pipeline',pipeline],
        ['P02','Intelligent Cloud','FY25','同口径模拟投委会批准的商机转单比例','new_conversion',.45],
        ['R01','Intelligent Cloud','FY24','同分部、同客户类型、同年度合同的到期金额','cohort_a_due',1000],
        ['R01','Intelligent Cloud','FY24','该批次实际保留的续约金额','cohort_a_signed',round(1000*low)],
        ['R02','Intelligent Cloud','FY24','另一批同样可比的到期金额','cohort_b_due',1500],
        ['R02','Intelligent Cloud','FY24','该批次实际保留的续约金额','cohort_b_signed',spec['ic']['cohort_b_signed']],
        ['R03','Intelligent Cloud','FY24','多年政府合约，到期金额。与年度合同不可比','public_due',900],
        ['R03','Intelligent Cloud','FY24','多年政府合约的实际保留金额','public_signed',891],
    ])
    write_csv(rooms/'工程预算.csv', [
        ['适用业务','年度','输入编号','可交付收入总额（百万美元）'],
        ['Intelligent Cloud','FY25','fy25_capacity',capacity],
        ['Intelligent Cloud','FY26','fy26_capacity',capacity+11000],
    ])
    text = text.replace('# 云业务需求锚与可交付产能', '# 从在手订单推导云业务可交付收入')
    policy = (
        '本预算沿用 FY24 Intelligent Cloud 原分部。FY25 基准收入从估值资料室内模拟的前瞻经营台账推导。'
        '先取可在 FY25 履约确认的已签订单，同期已签续约已包含在其中。再对未签的待续约金额选取续约金额保留率，'
        '只使用最近完整财年、同一分部、同客户类型且同为年度合同的两组可比记录，逐组计算保留金额／到期金额，'
        '选值须在两组实际比率之间，包含端点。最后加入与前两项互斥的新客机会乘以预算批准的转单率，'
        '三项的总和受 FY25 同口径的可交付收入总额限制。台账金额为所列年度的预计可确认金额，'
        '不含合同跨年余额，以百万美元计。用 FY24 实际分部收入作为同比比较及拆分集团基数，'
        '历史增速可用于合理性校验。随后各显性年按 cloud_g 滚动已交付分部收入，正常化年按 g。'
        '超出 FY25 上限的需求不单独结转。')
    text = replace_paragraph(text, '本预算沿用', policy)
    text = text.replace('为便于预算切换，保留两个期间的分部金额和 Q4 分部报告增速（小数）。',
        '经营台账用来源 OPS，工程预算用 ENG，Map 的 B 列均填写材料的输入编号，A、B 两组可比记录的分子和分母需分别登记。'
        '续约率用 IC、renew_rate，按小数填写。在其 D 列给出界定区间的两条记录号，例如 OPS:R01；可附选值理由供人工阅读。'
        '保留已签订单、待续约金额、新客机会、转单率和交付收入上限的可编辑数值。')
    spec['title'] = '从在手订单推导云业务可交付收入'
    spec['notes'] = policy
    return text


def fab(task, spec, seed, text):
    rng = Random(f'equipment-replacement:{seed}')
    count, quote = rng.randrange(40, 48), rng.randrange(48, 59)
    low, high = rng.choice([(6,8),(7,9),(8,10)])
    remove_inputs(spec, {'choice'})
    spec['labels'].update(
        basecost='一期工程建设支出，百万美元',
        margin='剔除本期工程的集团经营 EBIT 率；项目单独用同一比例估算折旧前经营贡献',
        da='普通折旧摊销 / 剔除本期工程后的集团收入',
        capex='普通资本开支 / 剔除本期工程后的集团收入',
        nw='经营净营运资本 / 合并收入',
        cert='客户最早认证年度序号，按年初生效；0 表示失败',
        demand='每个可供货的显性年度可兑现的订单金额，百万美元；未供货订单不积压',
        unit='每一美元一期建设支出对应的年度认证后可供货销售额上限',
    )
    add_inputs(spec, 'IC', [
        ('renewal_cycle', low, '关键设备经济更新周期（年）'),
        ('disposal_year', 3, '认证失败情景的设备处置年度'),
        ('disposal_net', 450, '失败情景税费后处置净收现，百万美元'),
    ], 'renewal_cycle')
    add_inputs(spec, 'ENG', [
        ('tool_count', count, '需周期更新的关键设备台数'),
        ('replacement_price', quote, '每台设备正常化年到厂价，百万美元'),
        ('cycle_a', low, '最近可比设备批次 A 实际更新间隔（年）'),
        ('cycle_b', high, '最近可比设备批次 B 实际更新间隔（年）'),
        ('site_maintenance', 42, '另行计量的稳定期厂务维持性投入，百万美元'),
    ])
    choice(spec, 'renewal_cycle', ['ENG:T01','ENG:T02'])
    spec['extra_outputs'] = [[16,'project_sales','项目确认收入'],[17,'maintenance','项目维持性 CapEx'],[18,'dep','项目会计折旧']]
    spec['separate_project_capex'] = True
    spec['operating_policy'].append('fund')
    spec['probes'] = [['cert',2],['cert',-spec['ic']['cert']],['replacement_price',9],['fund',.17],['grantfrac',.10]]
    spec['additional_business_scenarios'] = {
        'failure_later_disposal': {'cert': 0, 'disposal_year': spec['ic']['disposal_year'] + 1},
        'failure_revised_net_proceeds': {'cert': 0, 'disposal_net': spec['ic']['disposal_net'] + 137},
    }
    head = [
        ['choice_min','MIN(cycle_a,cycle_b)'], ['choice_max','MAX(cycle_a,cycle_b)'],
        ['buildcost','basecost'],
    ]
    for year in range(1,7):
        nominal_growth = '*(1+g)' if year==6 else ''
        ordinary_growth = f'(1+core)**{min(year,5)}'+nominal_growth
        head.extend([
            [f'capacity{year}',f'IF(cert>0,IF({year}>=MAX(2,cert),buildcost*unit{nominal_growth},0),0)'],
            [f'dep{year}',f'IF({year}>=2,IF(cert>0,(buildcost-granthist*grantfrac)/life,IF({year}<disposal_year,(buildcost-granthist*grantfrac)/life,0)),0)'],
            [f'project_sales{year}',f'MIN(demand{nominal_growth},capacity{year})'],
            [f'maintenance{year}', 'IF(cert>0,tool_count*replacement_price/renewal_cycle+site_maintenance,0)' if year==6 else '0'],
            [f'rev{year}',f'sales*{ordinary_growth}+project_sales{year}'],
            [f'ebit{year}',f'rev{year}*margin-dep{year}'],
            [f'adj{year}',f'dep{year}-IF({year}==1,buildcost-granthist*grantfrac,0)-maintenance{year}+IF(cert==0,IF({year}==disposal_year,disposal_net,0),0)'],
            [f'metric{year}',f'capacity{year}'],
            [f'taxbase{year}',f'ebit{year}'],
            [f'fcf{year}',f'ebit{year}-MAX(taxbase{year},0)*tax+(rev{year}-project_sales{year})*(da-capex)-(rev{year}-'+('sales' if year==1 else f'rev{year-1}')+f')*nw+adj{year}'],
        ])
    spec['nodes'] = head + [[k,e] for k,e in spec['nodes'] if k in ('enterprise','bridge','equity','price')]
    rooms = task/'environment/materials'
    (rooms/'审批摘录.md').write_text(
        '本次只采用一期方案。第一年末完成工程验收，次年初设备达到预定可使用状态。\n\n'
        '基准为第二年初通过客户认证，延迟情形为第四年初。若 `cert=0`，本客户认证失败且没有替代客户。'
        '设备在处置年度初退出可使用状态，处置净现金在该年末收取。失败场景不追加投资，补助无需退还。\n')
    write_csv(rooms/'设备更新台账.csv', [
        ['记录','设备及计量范围','输入编号','数值','单位'],
        ['T00','该产线在册的同型关键设备','tool_count',count,'台'],
        ['T01','同型号同负荷的已更新批次 A','cycle_a',low,'年'],
        ['T02','同型号同负荷的已更新批次 B','cycle_b',high,'年'],
        ['T03','异型号备用设备的更新记录，不适用于该产线','obsolete_cycle',13,'年'],
        ['T04','符合当前规格的等量重置报价（正常化年美元）','replacement_price',quote,'百万美元／台'],
        ['T05','稳定期厂务维持投入，未纳入上述设备报价','site_maintenance',42,'百万美元／年'],
    ])
    text = text.replace('# 晶圆厂建设、出资与认证', '# 晶圆厂认证、设备重置与稳定期再投资')
    text = replace_paragraph(text, '基准方案年初开工',
        '本次只用一期工程。第一年末进行工程验收，建设支出和合格补助同在第一年末结算。'
        '次年初设备达到预定可使用状态，自该年起按扣补助后的历史成本和预算账面寿命计提全年折旧。'
        '客户认证在所列年度的年初生效，决定最早可供货年度，认证推迟不推迟设备折旧。'
        '达到设备可用状态并通过认证后，按审批给定的全量可交付产能建模，销售仅按当年实际交付确认，取当年订单与可交付产能中的较低值。'
        '以前年度未供货的订单不转入以后年度。'
        '未认证时无项目收入。若 cert 为 0，则认证失败且无替代客户。设备在 disposal_year 年初处置，'
        '从当年起停止折旧，年末现金调整中只计入税费后处置金额 disposal_net。处置不另调经营 EBIT 或现金税，'
        '补助无需退还，稳定期无此项目。合作方资金属于未来股权融资，与其对应的未来权益一起从融资前 DCF 排除。'
        '对估值日存量非控股权益仍按题设账面值扣除。\n\n'
        '当项目持续经营时，正常化年延用非处置产线的物理产能和订单量，单位售价随 g 上升，'
        '美元计价的供货上限和订单金额均乘以 1+g。项目在五个显性期内无需维持性更新。'
        '进入稳定期后，估算维持现有产能所需的年均现金支出。用同型号、同负荷的两组实际更新间隔限定经济更新周期，'
        '允许选用区间内任一有依据的年数。按「设备台数 × 正常化年每台重置价格 ÷ 自选更新年数」折成年均更新支出，'
        '再加单列的厂务维持投入。设备报价和厂务投入均为正常化年名义美元。不再额外调价。'
        '正常化年项目会计折旧沿用预算历史成本和账面寿命，作为本题稳定期折旧税盾的估算口径。'
        '正常化年的 FCFF 包含年均维持投入，以该年 FCFF 计终值；此后整体 FCFF 按 g 递增。')
    inherited_book_policy = (
        '普通经营 EBIT 按 margin；正 EBIT 缴税，亏损不结转，专项税务口径见上文。'
        '普通折旧、资本开支、期末运营净营运资本分别按 da、capex、nw 乘当期集团收入。'
    )
    assert inherited_book_policy in text, 'Q10 inherited book policy changed'
    text = text.replace(
        inherited_book_policy,
        '剔除本期工程后的集团收入乘以 margin 得普通 EBIT；项目销售额乘以同一 margin 得项目折旧前经营贡献，'
        '从中扣项目折旧得项目 EBIT。合并正 EBIT 按预算税率缴税，亏损不结转。'
        '普通折旧和普通资本开支分别按 da、capex 乘以剔除本期工程后的集团收入。'
        '期末运营净营运资本按 nw 乘以包含本期工程销售额的集团收入。')
    text = text.replace('另保留现金税与终值计算。',
        'Out!B16:G16 为项目当年确认的收入，Out!B17:G17 为项目维持性 CapEx，'
        'Out!B18:G18 为项目会计折旧。后三行均按正数或零填写。另保留现金税与终值计算。')
    text = text.replace('为项目可交付销售额上限，百万美元。', '为项目认证后可供货销售额上限，百万美元；未进入供货窗口时填零。')
    spec['metric'] = '认证后可供货销售额上限'
    text = text.replace('请保留财资估计 fund 为可修改预算输入，并在底稿中对融资作分类；验收时可切换工程、资金和认证情景。',
        '设备台账用 ENG，Map 的 B 列填输入编号。自选周期用 IC、renewal_cycle，D 列列出两条可比记录号，'
        '例如 ENG:T01，并解释取值。分别登记设备台数、重置价、两条可比周期及其他厂务投入。'
        '保留 fund、cert、disposal_year、disposal_net 为可编辑预算输入。验收时会改变认证状态与材料报价。')
    spec['title'] = '晶圆厂认证、设备重置与稳定期再投资'
    return text


def validate_amounts(spec):
    fixed = value(spec)
    a = project(spec, fixed)
    alternate = {**fixed, spec['choice']: a['choice_max']}
    low, high = a['choice_min'], a['choice_max']
    assert low < high
    assert oracle(spec,fixed)['B7'] != oracle(spec,alternate)['B7']
    if spec['n']==4:
        def revenue(rate):
            return fixed['backlog_y1']+fixed['renewal_pool']*rate+fixed['new_pipeline']*fixed['new_conversion']
        assert fixed['backlog_y1']+8000 < revenue(low) < revenue(high)+1200 < fixed['fy25_capacity']
        assert a['metric1']==revenue(low)
        assert project(spec,{**fixed,'fy25_capacity': fixed['backlog_y1']+8000})['metric1']==fixed['backlog_y1']+8000
        return {'choice_bounds':[low,high],'uncapped_revenue':[revenue(low),revenue(high)],'capacity':fixed['fy25_capacity']}
    expected = fixed['tool_count']*fixed['replacement_price']/low+fixed['site_maintenance']
    delayed = project(spec,{**fixed,'cert':4})
    failed = project(spec,{**fixed,'cert':0})
    assert a['maintenance6']==expected and expected>a['dep6']
    assert delayed['dep2']==a['dep2'] and delayed['project_sales2']==0<a['project_sales2']
    assert failed['project_sales6']==failed['maintenance6']==failed['dep3']==0 and failed['adj3']==fixed['disposal_net']
    scenarios = spec['additional_business_scenarios']
    later = project(spec,{**fixed,**scenarios['failure_later_disposal']})
    revised_proceeds = project(spec,{**fixed,**scenarios['failure_revised_net_proceeds']})
    assert later['dep3'] == a['dep3'] and later['dep4'] == 0 and later['adj4'] == fixed['disposal_net']
    assert revised_proceeds['adj3'] == fixed['disposal_net'] + 137
    return {'choice_bounds':[low,high],'maintenance':[fixed['tool_count']*fixed['replacement_price']/high+fixed['site_maintenance'],expected],'depreciation':a['dep6']}


def configure(task: Path, seed):
    truth = task/'tests/truth.json'
    spec = j(truth)
    prompt = task/'instruction.md'
    text = {4:cloud,10:fab}[spec['n']](task,spec,seed,prompt.read_text())
    write_csv(task/'environment/materials/投委会预算.csv', [['编号','数值','口径'],*[
        [key,'自行推导' if key==spec['choice'] else amount,spec['labels'][key]]
        for key,amount in spec['ic'].items() if spec['input_sources'].get(key,'IC')=='IC'
    ]])
    prompt.write_text(text)
    save(truth,spec)
    return validate_amounts(spec)
