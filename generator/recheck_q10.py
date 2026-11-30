"""Replay submitted Q10 sheets under controlled evidence and reporting adapters."""
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,'/tests')
import grade

TARGET=Path('/review/results')
ORIGINAL_PARSE=grade.parsebook
LOAD=grade.load_workbook

EXPECTED_FORMULAS={
    'ds': {'Out':{'G14':'=Calc!G18','G17':'=Calc!G16'},
           'Calc':{'G19':'=G13+G14+G9-G15-G16-G17+G18'}},
    'gpt': {'Out':{'G14':'=Schedule!G23','G17':'=Schedule!G24'},
            'Schedule':{'B21':'=IF(B2=1,Inputs!$B$15*Inputs!$B$16,0)',
                        'G25':'=G15+G16-G17-G19+G23-G24'}},
}


def ledger_map(book, spec, ledger):
    """Require a unique ENG record, agreeing input label and single concrete cell."""
    previous=ORIGINAL_PARSE(book,spec)
    mapped={}
    rows=list(book['Map'].iter_rows(min_row=2,max_col=4,values_only=True))
    for index,(source,record,address,basis) in enumerate(rows,2):
        if source!='ENG' or record not in ledger or len(ledger[record])!=1:
            continue
        if basis not in (f'设备更新台账:{record}','设备更新台账.csv'):
            continue
        entry=ledger[record][0]
        key=entry['输入编号']
        if key in previous or spec.get('input_sources',{}).get(key)!='ENG':
            continue
        cell=re.fullmatch(r'(In|Inputs)!\$?B\$?([1-9]\d*)',str(address))
        if not cell:
            continue
        sheet,row=cell.groups()
        row=int(row)
        label=book[sheet][f'A{row}'].value
        value=book[sheet][f'B{row}'].value
        same_addr=sum(str(a).replace('$','').replace("'","").casefold()==str(address).replace('$','').casefold()
                      for _,_,a,_ in rows)
        if label!=key or same_addr!=1 or not grade.close(value,float(entry['数值']),1e-8):
            continue
        mapped[index]={'record':record,'input_id':key,'address':address,'value':value}
    return {i:x for i,x in mapped.items() if sum(y['input_id']==x['input_id'] for y in mapped.values())==1}


def summarize(score):
    return {'score':score['total'],'reward':score['reward'],'axes':score['axes'],'missing':score['missing'],
            'deductions':{k:v[1]-v[2] for k,v in score['checks'].items() if v[1]!=v[2]}}


def change_rows(replay, scenario, cells):
    now=replay['observed'][scenario]
    base=replay['observed']['base']
    gold=replay['expected'][scenario]
    goldbase=replay['expected']['base']
    return {k:{'baseline':base[k],'recalculated':now[k],'delta':now[k]-base[k],'expected_delta':gold[k]-goldbase[k]}
            for k in cells}


def amend_gpt_counterfactual(book, name, spec):
    if name in ('grant_only','grant_and_shares'):
        inputs=book['Inputs']
        inputs['A30']='FY2025 CHIPS capital-related incentives'
        inputs['B30']=spec['facts']['granthist']['num']
        book['Map'].append(('INT25','L6677','Inputs!B30','Sensitivity: use published FY2025 gold'))
        work=book['Schedule']
        for c in grade.COL:
            old=work[c+'10'].value
            adjusted=old.replace('Inputs!$B$15*(1-Inputs!$B$16)','(Inputs!$B$15-Inputs!$B$30*Inputs!$B$16)')
            assert old!=adjusted
            work[c+'10']=adjusted
            assert work[c+'21'].value==f'=IF({c}2=1,Inputs!$B$15*Inputs!$B$16,0)'
            work[c+'21']=f'=IF({c}2=1,Inputs!$B$30*Inputs!$B$16,0)'
    if name in ('shares_only','grant_and_shares'):
        assert book['Inputs']['B6'].value==4995 and book['Map']['B6'].value=='L2685'
        book['Inputs']['B6']=spec['facts']['shares']['num']
        book['Map']['B6']='L4883'
        book['Map']['D6']='INT25:L4883'


def replay(model, spec, ledger):
    book_path=Path('/review')/f'{model}.xlsx'
    official=json.loads((Path('/review')/f'{model}.json').read_text())
    book=LOAD(book_path)
    for sheet,formulas in EXPECTED_FORMULAS[model].items():
        for cell,expression in formulas.items():
            assert book[sheet][cell].value==expression,(model,sheet,cell,book[sheet][cell].value)
    for c in grade.COL:
        if model=='ds':
            assert book['Out'][c+'14'].value==f'=Calc!{c}18'
            assert book['Out'][c+'17'].value==f'=Calc!{c}16'
            assert book['Out'][c+'18'].value==f'=Calc!{c}9'
            assert book['Calc'][c+'19'].value==f'={c}13+{c}14+{c}9-{c}15-{c}16-{c}17+{c}18'
        else:
            assert book['Out'][c+'14'].value==f'=Schedule!{c}23'
            assert book['Out'][c+'17'].value==f'=Schedule!{c}24'
            assert book['Schedule'][c+'25'].value==f'={c}15+{c}16-{c}17-{c}19+{c}23-{c}24'
    mapping=ledger_map(book,spec,ledger)
    assert {x['record'] for x in mapping.values()}=={'T00','T01','T02','T04','T05'}
    results={}
    replay_names=['frozen','eng_alias','cash_display']
    if model=='gpt':
        replay_names+=['grant_only','shares_only','grant_and_shares']
    for name in replay_names:
        def parse(wb,truth,split=None):
            if name!='frozen':
                for index,entry in mapping.items():
                    wb['Map'][f'B{index}']=entry['input_id']
            return ORIGINAL_PARSE(wb,truth,split)

        def load(path,*args,**kwargs):
            wb=LOAD(path,*args,**kwargs)
            if name not in ('frozen','eng_alias') and kwargs.get('data_only'):
                # Reconcile separate reported rows already included in original FCFF.
                out=wb['Out']
                for c in grade.COL:
                    depreciation = out[c+'18'].value if model=='ds' else 0
                    out[c+'14']=out[c+'14'].value+depreciation-out[c+'17'].value
            if name in ('grant_only','shares_only','grant_and_shares') and not kwargs.get('data_only'):
                amend_gpt_counterfactual(wb,name,spec)
            return wb

        grade.parsebook=parse
        grade.load_workbook=load
        result=grade.verification(book_path,spec)
        results[name]=result
        (TARGET/f'{model}-{name}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    frozen,alias,display=(results[k] for k in ('frozen','eng_alias','cash_display'))
    for k in ('total','reward','axes','checks','missing','scenario_status','absolute_misses'):
        assert frozen[k]==official[k],k
    assert frozen['expected']==alias['expected']==display['expected']
    assert all(alias['observed'][scenario]==values for scenario,values in frozen['observed'].items())
    assert all(row[k]==display['observed'][scenario][k]
               for scenario,row in alias['observed'].items() for k in row if k[1:]!='14')
    own_shares=book['In' if model=='ds' else 'Inputs']['B6'].value
    assert grade.close(alias['observed']['base']['B8']/own_shares,alias['observed']['base']['B9'],1e-8)
    return {'replays':{k:summarize(v) for k,v in results.items()},'mapping':mapping,
            'replacement_price_probe':change_rows(alias,'business2',('G14','G17','G5','B7','B8','B9')),
            'certification_failure':{k:alias['observed']['business1'][k] for k in ('G16','G17','G18')},
            'base':{k:{'submitted':alias['observed']['base'][k],'expected':alias['expected']['base'][k]}
                    for k in ('B14','C18','B9','G17','G14','G5')},
            'share_input':own_shares,'per_share_division_correct_with_own_shares':True}


def main():
    spec=json.loads(Path('/tests/truth.json').read_text())
    with Path('/review/设备更新台账.csv').open(newline='',encoding='utf-8-sig') as f:
        ledger={}
        for row in csv.DictReader(f):
            ledger.setdefault(row['记录'],[]).append(row)
    results={model:replay(model,spec,ledger) for model in ('gpt','ds')}
    assumptions={**grade.value(spec),'renewal_cycle':7}
    gold={}
    for k,v in [('FY2025_CHIPS',769),('FY2024_CHIPS',1000),('construction_cost',assumptions['basecost'])]:
        effective={**assumptions,'granthist':v}
        p=grade.project(spec,effective)
        gold[k]={'base':v,'grant':assumptions['grantfrac']*v,'net_construction_cashflow':p['adj1'],
                 'book_depreciation':p['dep2'],'price_if_only_grant_basis_differs':p['price']}
    (TARGET/'summary.json').write_text(json.dumps({'results':results,'grant_basis':gold},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:{a:b['score'] for a,b in v['replays'].items()} for k,v in results.items()}))


if __name__=='__main__':
    main()
