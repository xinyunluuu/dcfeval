"""Evidence-backed operating-ledger identifiers and Q10 cash presentation."""
import csv
import re

LEDGERS={'q04-ms24':('OPS','经营台账.csv'),'q10-int25':('ENG','设备更新台账.csv')}


def install_contract(task, spec, *, task_id=None):
    """Build the reviewer metadata from the exact public ledger for this seed."""
    source, filename=LEDGERS[task_id or task.name]
    root=task/'environment/materials'
    with (root/filename).open(newline='',encoding='utf-8-sig') as f:
        groups={}
        for row in csv.DictReader(f):
            groups.setdefault(row['记录'],[]).append(row['输入编号'])
    aliases={}
    for record, keys in groups.items():
        if len(keys)==1:
            aliases[record]=keys[0]
        else:
            for suffix in ('due','signed'):
                matches=[key for key in keys if key.endswith('_'+suffix)]
                if len(matches)==1:
                    aliases[f'{record}_{suffix}']=matches[0]
    aliases={record:key for record,key in aliases.items() if spec['input_sources'].get(key)==source}
    assert len(aliases)==(8 if source=='OPS' else 5)
    spec['operating_ledger']={'source':source,'filename':filename,'aliases':aliases}
    if source=='ENG':
        budget=root/'投委会预算.csv'
        with budget.open(newline='',encoding='utf-8-sig') as f:
            rows=list(csv.reader(f))
        entry,=[row for row in rows if row and row[0]=='grantfrac']
        entry[2]='首年末模拟现金补助 = grantfrac × INT25 披露的 FY2025 CHIPS Act 资本相关激励（L6677–L6678，769 百万美元）；申报时仅录入比例'
        with budget.open('w',newline='',encoding='utf-8') as f:
            csv.writer(f).writerows(rows)
        note=root/'审批摘录.md'
        sentence='首年末模拟现金补助 = grantfrac × 769 百万美元。769 为 INT25 在 FY2025 确认的 CHIPS Act 资本相关激励（L6677–L6678）。以该现金补助扣减一期建设成本和折旧基数。'
        old=note.read_text()
        if sentence not in old:
            note.write_text(old.rstrip()+'\n\n'+sentence+'\n')
        spec.pop('manual_review',None)
        spec['q10_cash_layout']=True


def map_aliases(book, spec):
    """Resolve public record IDs through source, key and unique numeric address."""
    ledger=spec['operating_ledger']
    rows=list(book['Map'].iter_rows(min_row=2,max_col=4,values_only=True))
    normalized=lambda addr: str(addr).strip().replace('$','').replace("'","").casefold()
    addresses=[normalized(addr) for _,_,addr,_ in rows]
    candidates={}
    for i,(src,record,addr,basis) in enumerate(rows,2):
        if not all(isinstance(x,str) for x in (src,record,addr,basis)):
            continue
        src,record,addr,basis=(x.strip() for x in (src,record,addr,basis))
        key=ledger['aliases'].get(record)
        allowed={f"{ledger['source']}:{record}",ledger['filename'],f"{ledger['filename'].removesuffix('.csv')}:{record}"}
        if src.upper()!=ledger['source'] or key is None or basis not in allowed:
            continue
        cell=re.fullmatch(r"'?([^'!]+)'?!\$?([A-Za-z]{1,3})\$?([1-9]\d*)",addr)
        if not cell or addresses.count(normalized(addr))!=1:
            continue
        tab,column,number=cell.groups()
        if tab not in book:
            continue
        target=book[tab][f'{column.upper()}{number}']
        # The label corroborates row identity. Exact amounts are checked independently by the grader.
        if target.column<2 or str(book[tab].cell(target.row,target.column-1).value).strip()!=key:
            continue
        if type(target.value) not in (int,float):
            continue
        candidates[i]=key
    direct={str(ref).strip() for src,ref,_,_ in rows if str(src).strip().upper()==ledger['source']}
    return {i:key for i,key in candidates.items() if key not in direct and list(candidates.values()).count(key)==1}


def reconcile_q10_cash(available, own, cases, columns, flags, close):
    """Select one cash presentation, consistently supported in every evaluated scenario."""
    modes=(('net',0,0),('maintenance_separate',0,-1),('depreciation_and_maintenance_separate',1,-1))
    if not all(flags[f'{col}{row}'] for col in columns for row in (5,14,17,18)):
        return 'net'
    for mode, depreciation, maintenance in modes:
        try:
            assessments=[]
            for scenario, observed in available.items():
                if scenario not in cases:
                    continue
                inputs={**own,**cases[scenario]}
                for j,col in enumerate(columns):
                    revenue,ebit,adjustment,project,capex,dep=(observed[f'{col}{n}'] for n in (12,13,14,16,17,18))
                    prior=observed[columns[j-1]+'12'] if j else inputs['sales']
                    adjusted=adjustment+depreciation*dep+maintenance*capex
                    before=ebit-max(0,ebit)*inputs['tax']+(revenue-project)*(inputs['da']-inputs['capex'])-(revenue-prior)*inputs['nw']
                    assessments.append((observed,col,adjusted,close(observed[col+'5'],before+adjusted)))
        except (TypeError,KeyError,ValueError):
            continue
        if assessments and all(ok for _,_,_,ok in assessments):
            for observed,col,adjusted,_ in assessments:
                observed[col+'14']=adjusted
            return mode
    return 'net'
