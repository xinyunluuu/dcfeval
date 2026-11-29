"""Apply release-2 timing and measurement conventions to generated task prompts."""

REPLACEMENTS = {
    3: ('起租年初一次计入投入，之后按寿命折旧；当年即可全年供货。',
        '起租年度年初交付并确认经济性投入，当年即可全年供货并计提全年折旧。按本预算的年末近似，将整笔投入计入起租年度 FCFF，与该年其他现金流一并按年末折现。'),
    6: ('以期末 Hulu SVOD Only 订阅数与全年该产品 ARPU 对历史收入作预算归集，余量为其余业务。',
        '本预算以期末 Hulu SVOD Only 订阅数 × 全年该产品平均月 ARPU × 12 作为历史全年收入的模拟代理值，集团收入余量归集至其余业务。'),
    8: ('第五年的一部分在第六年才兑现（两期均须处于可实现期）。',
        '第五年如处于可实现期，按预算比例扣留当年节税额至第六年兑现。若期限恰于第五年结束，被扣留的部分到期失效，第六年收现为零。'),
    9: ('正常化年全集团转永续增长。','正常化年度对外业务及分部内部收入均从上年金额按 g 增长；内部收入仍全额抵销。'),
    10: ('终值年项目收入随 g 增长，项目维护投入等于当年项目折旧。',
         '设备于完工次年年初达到预定可使用状态，并自该年计提全年折旧。客户认证决定最早供货年度，认证推迟时仍按上述设备日历折旧。正常化年度沿用上年的物理产能和订单件数，单位售价增长 g，故以美元计的产能上限和订单金额都从上年乘以 1+g。项目维护投入等于当年项目折旧。')
}

def revised_instruction(number, text):
    if number not in REPLACEMENTS:
        return text
    old, new = REPLACEMENTS[number]
    if new in text and old not in text:
        return text
    if text.count(old) != 1:
        raise ValueError(f'Q{number:02} public convention has changed; check before publishing')
    return text.replace(old, new)
