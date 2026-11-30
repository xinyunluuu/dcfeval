"""Present original Harbor outcomes beside the new offline replay."""
import csv
from hashlib import sha256
from summary import ROOT, NAMES as TITLES, j

RELEASE=ROOT/'release-v4.2'
NAMES={'ds':'DeepSeek V4 Pro','gpt':'GPT‑5.6 Sol'}

def timing_rates(histories, archived):
    reviewed=ROOT/'冻结实测/主集逐卷复核/定向复算'
    audit=j(reviewed/'preflight.json')
    assert audit['model_api_calls']==0
    first_year, second_year, other, official = {}, {}, {}, {}
    for model in NAMES:
        key=f'Q09-{model}'
        assert audit['jobs'][key]['original_book_sha256']==archived[key]['book_sha256']
        alternative=j(reviewed/key/'result.json')
        second_year[model]=int(alternative['reviewed_reward'])
        first_year[model]=int(histories[(9,model)][0]['reward'])
        current=[row for (_,m),(row,_,_) in histories.items() if m==model]
        assert len(current)==12
        official[model]=sum(row['original_reward']==1 for row in current)
        other[model]=sum(row['reward']==1 for row in current)-first_year[model]
    assert first_year=={'ds':0,'gpt':1} and second_year=={'ds':1,'gpt':0}
    modes=(
        ('正式成绩',official),
        ('离线复核，Q09 首年起量增', {m:other[m]+first_year[m] for m in NAMES}),
        ('离线复核，Q09 次年起量增', {m:other[m]+second_year[m] for m in NAMES}),
        ('离线复核，Q09 两种起算均接受', {m:other[m]+max(first_year[m],second_year[m]) for m in NAMES}),
    )
    return ['','## Q09 起算口径与主集通过率','',
            '原题写「外部业务第一年价格更新，以后按 exvol 增量」，更自然地支持第二年起量增。预算写「外部客户数量年度增速」，'
            '没有给起算年。把该年度增速从第一个预测年应用，也有材料依据。金标采用首年量价同时变动。'
            '[原投放题面](../冻结实测/tasks/v3/q09-int25/instruction.md) · [投放预算](../冻结实测/tasks/v3/q09-int25/environment/materials/投委会预算.csv)','',
            '| 口径 | DeepSeek V4 Pro | GPT‑5.6 Sol |','|---|---:|---:|',
            *['| '+name+' | '+' | '.join(f'{num[m]}/12（{num[m]/12:.1%}）' for m in NAMES)+' |' for name,num in modes],
            '',
            '首年规则下，DeepSeek Q09 为 67 / 0，GPT 为 100 / 1。次年规则下，DeepSeek 为 100 / 1，GPT 未通过。'
            'GPT 的次年回执沿用当时的来源绑定规则，现金拆项会影响诊断分，但首年集团及分部收入均已与次年金标不同，通过判定可直接核对。'
            '两种均接受时，每份表须在同一个起算口径下完整通过全部检查。'
            '[次年规则 DeepSeek 回执](../冻结实测/主集逐卷复核/定向复算/Q09-ds/result.json) · [次年规则 GPT 回执](../冻结实测/主集逐卷复核/定向复算/Q09-gpt/result.json) · [原卷对照预检](../冻结实测/主集逐卷复核/定向复算/preflight.json) · [逐题 CSV](12题成绩总表.csv)']

def consolidated(current):
    previous=ROOT/'release-v4.1'
    archived=j(previous/'archived-replay/results.json')
    frozen=ROOT/'冻结实测/主集逐卷复核/回执'
    histories={}
    for number in range(1,13):
        for model in NAMES:
            key=f'Q{number:02}-{model}'
            if number in (4,10):
                row=current[key.lower()]
                formal=ROOT/row['original_scorecard']
                reviewed=RELEASE/row['receipt']
            else:
                row=archived[key]
                assert row['contract']=='release-v4.1'
                formal=frozen/key/'scorecard.json'
                reviewed=previous/row['receipt']
            assert sha256(reviewed.read_bytes()).hexdigest()==row.get('receipt_sha256',row.get('sha256'))
            for path,score,reward in ((formal,row['original_score'],row['original_reward']),
                                      (reviewed,row['score'],row['reward'])):
                card=j(path)
                assert card.get('total',card.get('score'))==score
                assert card.get('reward', int(card.get('passed',False)))==reward
            histories[(number,model)]=(row,'../'+formal.relative_to(ROOT).as_posix(),
                                       '../'+reviewed.relative_to(ROOT).as_posix())
    with (RELEASE/'12题成绩总表.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f)
        out.writerow(['题目','任务','模型','正式分','正式reward','复核分','复核reward','正式回执','复核回执'])
        for (number,model),(row,formal,reviewed) in histories.items():
            out.writerow([f'Q{number:02}',TITLES[number-1],NAMES[model],row['original_score'],
                          row['original_reward'],row['score'],row['reward'],formal,reviewed])
    text=['# 12 道主集题成绩总表','',
          '表中每格为“诊断分 / Harbor reward”，reward 为 1 表示通过。正式分来自模型实际作答时的评分，复核分来自对同一份 Excel 的离线验收。'
          'Q04、Q10 使用经营证据版补测结果。每个分数链接到对应回执，实测题面与当前发布版的差异见逐题对照。'
          '[题面、材料与原始 Excel](题面与实测对照.md)','',
          '| 题目 | DeepSeek 正式 | DeepSeek 复核 | GPT‑5.6 Sol 正式 | GPT‑5.6 Sol 复核 |',
          '|---|---:|---:|---:|---:|']
    for number,title in enumerate(TITLES,1):
        cells=[]
        for model in NAMES:
            row,formal,reviewed=histories[(number,model)]
            cells.append(f"[{row['original_score']:g} / {row['original_reward']:g}]({formal})")
            cells.append(f"[{row['score']:g} / {row['reward']:g}]({reviewed})")
        text.append('| '+' | '.join([f'Q{number:02} {title}',*cells])+' |')
    text.extend(timing_rates(histories,archived))
    (RELEASE/'12题成绩总表.md').write_text('\n'.join(text)+'\n')

def main():
    results=j(RELEASE/'results.json')
    audit=j(RELEASE/'preflight.json')
    assert audit['model_api_calls']==0 and all(row['expected']==row['reward'] for row in results.values())
    consolidated(results)
    rows={k:results[k] for k in ('q04-ds','q04-gpt','q10-ds','q10-gpt')}
    refs=sum(v['kind']=='reference' and v['reward']==1 for v in results.values())
    pos=sum(v['kind']=='control' and v['reward']==1 for v in results.values())
    neg=sum(v['kind']=='control' and v['reward']==0 for v in results.values())
    lines=['# Q04、Q10 正式成绩与离线复核','',
           '正式成绩取自实际投放的 v4.1。复核使用同一份原 Excel，按 v4.2 评分规则重算。'
           'Q10 的 FY2025 补助公式已写入新版公开材料，评分金标仍使用原来的 769 百万美元基数。'
           '旧原卷只见过旧的材料。[离线预检](preflight.json) · [逐项数据](results.json)','',
           '| 任务 | 模型 | 正式分 / reward | 复核分 / reward | 原回执 | 复核回执 |',
           '|---|---|---:|---:|---|---|']
    for _,r in rows.items():
        n=r['task'][:3].upper()
        original=f"{r['original_score']:g} / {r['original_reward']:g}"
        reviewed=f"{r['score']:g} / {r['reward']:g}"
        lines.append(f"| {n} | {NAMES[r['model']]} | {original} | {reviewed} | [正式](../{r['original_scorecard']}) | [复核]({r['receipt']}) |")
    lines.extend(['','- Q04 的 DeepSeek 原卷通过可核对的台账记录号与输入标签建立绑定。恢复两个输入扰动及经营证据判据，91 分复核为 100 分。',
                  '- Q04 的 GPT 原卷仍漏计正常化年非云业务收入，43 分保持。',
                  '- Q10 的两份原卷在 Map 写了设备记录号。新规则接受同来源、可唯一绑定的别名，排除错字段、冲突和重复地址。'
                  '评分器识别一次且整份工作簿共用一种专项现金展示口径。可核对的维持性投入和折旧加回分项允许单列，'
                  'FCFF 和所有扰动的原金标与容差保持。DeepSeek 复核 62 分，GPT 复核 55 分。'
                  '两家都用了建设成本作为补助分母，GPT 的股数时点也有差异，因此两卷仍未通过。',
                  '',f'发布验收使用原参考表和现有正反对照。两题参考表 {refs}/2 通过，{pos} 份合法对照通过，{neg} 份错表全部拒绝。'
                  '其它 10 道题逐文件与 v4.1 相同。API 调用 0 次。[发布清单](manifest.json) · [机器可读成绩](正式与复核成绩.csv)'])
    (RELEASE/'复评报告.md').write_text('\n'.join(lines)+'\n')
    with (RELEASE/'正式与复核成绩.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['题目','模型','正式分','正式reward','复核分','复核reward','正式评分','复核评分'])
        for r in rows.values():
            writer.writerow([r['task'],NAMES[r['model']],r['original_score'],r['original_reward'],
                             r['score'],r['reward'],'../'+r['original_scorecard'],r['receipt']])
    version=['# DCFEval v4.2','',
             '本版发布 Q04、Q10 的等价输入编号规则，以及 Q10 的等价现金流展示口径。Q10 预算与审批摘录明确首年补助为 grantfrac × FY2025 的 CHIPS 激励额 769 百万美元，披露在 INT25 L6677–L6678。题目公开材料的改动仅在这两份 Q10 附件。新评分器沿用原有输入、公式、场景和容差。','',
             '[发布规则和正式、复核分对照](复评报告.md) · [新版预算](DCFEval/q10-int25/environment/materials/投委会预算.csv) · [新版审批摘录](DCFEval/q10-int25/environment/materials/审批摘录.md) · [发布清单](manifest.json)']
    (RELEASE/'版本说明.md').write_text('\n'.join(version)+'\n')


if __name__=='__main__':
    main()
