"""Deterministic diagnostics for a revision of an already approved DCF workbook."""
import json
import subprocess
import tempfile
from pathlib import Path
from openpyxl import load_workbook
from pilot import ALL, U, R, F, EV, EQ, PX, close, eps, truth, gold, cash, project, discount, bridge, bindings, M, support

def matches(obs, target, keys):
    return all(close(obs[k],target[k],eps(k)) for k in keys)

def score(path, scenario, instance):
    approved={**truth(instance),'rate':support(instance)[1][0]}
    book=load_workbook(path)
    current=bindings(book)
    if 'Out' not in book or not set(approved)<=set(current):
        return {'reward':0,'reason':'无法读取 Out 或有必需输入未绑定。'}
    own={k:current[k][1] for k in approved}
    revised={**approved,**scenario['edits']}
    note=book['Revision'] if 'Revision' in book else None
    def field(row):
        return str(note[f'B{row}'].value or '').strip() if note is not None else ''
    evidence={x.strip().upper() for x in field(3).replace('，',',').split(',') if x.strip()}
    shifts={k:own[k]-approved[k] for k in own if not close(own[k],approved[k],1e-8)}
    live_case={'price':own['price']+5,'P10.closed':own['P10.closed']+1100}
    formulas=all(book['Out'][k].data_type=='f' for k in ALL)
    results={}
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp);dest=base/'calc';dest.mkdir()
        for name,edits in [('now',{}),('stress',live_case)]:
            wb=load_workbook(path)
            for k,v in edits.items():
                s,a=current[k][0];wb[s][a]=v
            wb.save(base/(name+'.xlsx'))
        subprocess.run(['soffice','-env:UserInstallation='+(base/'profile').as_uri(),'--headless','--convert-to','xlsx:Calc MS Excel 2007 XML','--outdir',str(dest),str(base/'now.xlsx'),str(base/'stress.xlsx')],check=True,capture_output=True,timeout=180)
        for name in ('now','stress'):
            sheet=load_workbook(dest/(name+'.xlsx'),data_only=True)['Out']
            results[name]={k:sheet[k].value for k in ALL}
    now=results['now'];old=gold(approved);expected=gold(revised)
    def local():
        rs=[now[k] for k in R];fs=[now[k] for k in F]
        return (all(close(x,y) for x,y in zip(rs,project(own,[now[k] for k in U]))) and
                all(close(x,y) for x,y in zip(fs,cash(own,rs))) and close(now[EV],discount(own,fs)) and
                close(now[EQ],now[EV]+bridge(own)) and close(now[PX],now[EQ]/own['shares'],eps(PX)))
    try:
        local_ok=local()
        feasible=all(own[m+'.firm']<=now[k]+1e-4 and now[k]<=min(own[m+'.gross']-own[m+'.closed'],own[m+'.firm']+own['rate']*own[m+'.leads'])+1e-4 for m,k in zip(M,U))
        own0=gold(own);own1=gold({**own,**live_case})
        dynamic=formulas and all(close(results['stress'][k]-now[k],own1[k]-own0[k],eps(k)) for k in ALL)
    except (ArithmeticError,TypeError,ValueError):
        local_ok=feasible=dynamic=False
    checks={'decision':field(2).upper()==scenario['decision'],
            'evidence_ids':evidence==set(scenario['ids']),
            'evidence_limit':field(4).upper()==scenario['gap'],
            'changed_fields':set(shifts)==set(scenario['edits']),
            'revised_inputs':all(close(own[k],v,1e-8) for k,v in scenario['edits'].items()),
            'locked_inputs':all(close(own[k],approved[k],1e-8) for k in approved.keys()-scenario['edits'].keys()),
            'monthly_feasibility':feasible,'conditional_dcf':local_ok,'target_outputs':matches(now,expected,ALL),
            'editable_response':dynamic}
    return {'reward':int(all(checks.values())), 'checks':checks, 'changed_inputs':shifts,
            'expected_price_change':expected[PX]-old[PX],'submitted_price':now[PX],'approved_price':old[PX]}

if __name__=='__main__':
    root=Path('/tests');output=Path('/logs/verifier');output.mkdir(parents=True,exist_ok=True)
    if Path('/app/output.xlsx').is_file():
        from zipfile import BadZipFile
        try:result=score('/app/output.xlsx',json.loads((root/'scenario.json').read_text()),json.loads((root/'instance.json').read_text()))
        except BadZipFile:result={'reward':0,'reason':'invalid workbook'}
    else:result={'reward':0,'reason':'missing workbook'}
    (output/'scorecard.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (output/'reward.txt').write_text(str(result['reward'])+'\n')
