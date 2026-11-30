"""Compare three offline Q04 bindings while the frozen Excel and rubric stay fixed."""
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,'/tests')
import grade

BOOK=Path('/review/output.xlsx')
TARGET=Path('/review/results')
REQUIRED=('B01','R00')
ORIGINAL_PARSE=grade.parsebook


def candidates(book, truth, ledger, selected=None):
    """Resolve the exact document and record first, then corroborate the input row."""
    resolved={}
    addresses={}
    for row in book['Map'].iter_rows(min_row=2,max_col=4):
        source,ref,address,basis=(c.value for c in row)
        if isinstance(address,str) and '!' in address:
            normalized=address.replace('$','').replace("'","").casefold()
            addresses.setdefault(normalized,[]).append(row[1].row)
    for row in book['Map'].iter_rows(min_row=2,max_col=4,values_only=False):
        source,ref,address,basis=(c.value for c in row)
        if source!='OPS' or not isinstance(ref,str) or basis!=f'OPS:{ref}':
            continue
        if selected is not None and ref not in selected:
            continue
        if ref in truth['ic'] or not isinstance(address,str):
            continue
        token=re.fullmatch(r'([A-Z]\d\d)(?:_(due|signed))?',ref)
        addr=re.fullmatch(r"'?([^'!]+)'?!\$?B\$?([1-9]\d*)",address)
        if not token or not addr:
            continue
        record,component=token.groups()
        rows=ledger.get(record,[])
        if component is not None:
            rows=[x for x in rows if x['输入编号'].endswith('_'+component)]
        if len(rows)!=1:
            continue
        source_row=rows[0]
        key=source_row['输入编号']
        sheet,index=addr.groups()
        if key not in truth['ic'] or truth['input_sources'].get(key)!='OPS' or sheet!='Inputs':
            continue
        number=int(index)
        inputs=book[sheet]
        if (inputs[f'A{number}'].value,inputs[f'C{number}'].value,inputs[f'D{number}'].value)!=(key,'OPS',ref):
            continue
        if len(addresses[address.replace('$','').replace("'","").casefold()])!=1:
            continue
        cell=inputs[f'B{number}']
        if not grade.numeric(cell.value) or not grade.close(cell.value,float(source_row['金额或比率']),1e-8):
            continue
        resolved[row[1].row]={'annotated_record':ref,'canonical_id':key,'value':cell.value,
                              'worksheet':f'{sheet}!{cell.coordinate}','ledger':source_row}
    existing=ORIGINAL_PARSE(book,truth)
    return {r:x for r,x in resolved.items()
            if x['canonical_id'] not in existing and sum(e['canonical_id']==x['canonical_id'] for e in resolved.values())==1}


def main():
    spec=json.loads(Path('/tests/truth.json').read_text())
    raw=json.loads(Path('/review/scorecard.json').read_text())
    with Path('/review/经营台账.csv').open(newline='',encoding='utf-8-sig') as f:
        ledger={}
        for row in csv.DictReader(f):
            ledger.setdefault(row['记录'],[]).append(row)
    source=grade.load_workbook(BOOK)
    targeted=candidates(source,spec,ledger,set(REQUIRED))
    any_proven=candidates(source,spec,ledger)
    assert {m['annotated_record'] for m in targeted.values()}==set(REQUIRED)
    assert len(any_proven)==8
    # A naked repeat record and contradictory labels must not be inferred by amount.
    model=grade.load_workbook(BOOK)
    model['Map']['B16']='R01'
    model['Map']['D16']='OPS:R01'
    assert 16 not in candidates(model,spec,ledger)
    model=grade.load_workbook(BOOK)
    model['Inputs']['A10']='renewal_pool'
    assert 10 not in candidates(model,spec,ledger)
    model=grade.load_workbook(BOOK)
    model['Map']['B11']='B01'
    model['Map']['D11']='OPS:B01'
    model['Map']['C11']=model['Map']['C10'].value
    assert 10 not in candidates(model,spec,ledger)
    scenarios=(('original',{}),('two_identifiers',targeted),('verified_identifiers',any_proven))
    runs={}
    for name,changes in scenarios:
        def parse(workbook,truth,split=None):
            # Normalize only in the workload's parsed Map. Every perturbation copy is reopened
            # from the read-only original; the verifier's recalculation code remains untouched.
            for index,entry in changes.items():
                workbook['Map'][f'B{index}']=entry['canonical_id']
            return ORIGINAL_PARSE(workbook,truth,split)
        grade.parsebook=parse
        result=grade.verification(BOOK,spec)
        runs[name]=result
        (TARGET/f'{name}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    old,two,full=(runs[n] for n,_ in scenarios)
    for key in ('total','reward','axes','checks','missing','scenario_status','absolute_misses'):
        assert old[key]==raw[key],key
    for check in (two,full):
        assert check['expected']==old['expected']
        assert check['observed']['base']==old['observed']['base']
        assert all(check['observed'][s]==rows for s,rows in old['observed'].items())
    shocks=[]
    for i,(key,amount) in enumerate(spec['probes'][:2]):
        alias=next(x for x in targeted.values() if x['canonical_id']==key)
        scenario=f'business{i}'
        evidence=two['observed'][scenario]
        shocks.append({'probe':scenario,'input':key,'worksheet':alias['worksheet'],
                      'before':alias['value'],'after':alias['value']+amount,
                      'matched_outputs':len(evidence)-len(two['absolute_misses'][scenario]),
                      'total_outputs':len(evidence),'absolute_misses':two['absolute_misses'][scenario],
                      'per_share':{'observed':evidence['B9'],'gold':two['expected'][scenario]['B9'],
                                   'delta':evidence['B9']-two['observed']['base']['B9']},
                      'first_year_cloud_revenue':{'observed':evidence['B15'],'gold':two['expected'][scenario]['B15']}})
    summary={'official':{'score':raw['total'],'reward':raw['reward']},'mappings':any_proven,
             'replays':{n:{'score':s['total'],'reward':s['reward'],'axes':s['axes'],'missing':s['missing'],
                           'deductions':{k:v[1]-v[2] for k,v in s['checks'].items() if v[1]!=v[2]}}
                        for n,s in runs.items()},
             'probes':shocks,'renewal_rate':ORIGINAL_PARSE(source,spec)['renew_rate'][1],
             'renewal_band':raw['parameter_domain'],'identifier_controls':['ambiguous record rejected','conflicting input label rejected','reused address rejected']}
    (TARGET/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'replays':summary['replays'],'probes':shocks},ensure_ascii=False))


if __name__=='__main__':
    main()
