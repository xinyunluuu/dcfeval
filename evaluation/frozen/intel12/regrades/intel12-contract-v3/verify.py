"""Pre-register before running; only the verifier image may execute, with --network none."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json,subprocess
from lxml import etree as ET
from openpyxl import load_workbook
from rules import GOLD,oracle,close,OUT,tol

HERE=Path(__file__).resolve().parent
H=HERE.parents[1]; T=H/'DCFEval/intel-altera-v2'; OLD=H/'regrades/intel12-four-axis-v1'
REF=T/'solution/reference.xlsx'; IMAGE='sha256:1b7424ca9fae4255b4a6ce3e1372cdc8e511deb90dc4378ac6ec77de2b02176c'
def digest(p): return sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text())
def save(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def docker(*args): return subprocess.check_output(['docker',*map(str,args)],text=True).strip()
def fixture(path,cells):
    # Reuse the existing ZIP-level intervention method; whole-workbook converters
    # can silently change other cells. Preserve all unrelated package members.
    ns={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with ZipFile(REF) as src,ZipFile(path,'w') as dest:
        for item in src.infolist():
            data=src.read(item)
            change=[(a,t,v) for (sh,a,t),v in cells.items() if item.filename=='xl/worksheets/sheet%d.xml'%sh]
            if change:
                tree=ET.fromstring(data)
                for a,t,v in change:
                    target,=tree.xpath('//x:c[@r=$a]/x:'+t,namespaces=ns,a=a); target.text=str(v)
                data=ET.tostring(tree)
            dest.writestr(item,data)
def view(path):
    b=load_workbook(path)
    return {(s.title,c.coordinate):c.value for s in b for row in s for c in row if c.value is not None}
def main():
    assert docker('image','inspect','--format','{{.Id}}',IMAGE)==IMAGE
    old=read(OLD/'preflight.json')['common_fields']
    assert all(digest(T/p)==s for p,s in old['evidence_rendering'].items())
    assert all(close(oracle(GOLD)[k],read(T/'tests/expected.json')['base'][k],tol(k)) for k in OUT)
    fx=HERE/'controls'; fx.mkdir(exist_ok=True)
    reports=HERE/'reports'; reports.mkdir(exist_ok=True)
    real={k:next((H/'runs'/name/'jobs').glob('*/*/artifacts/app/output.xlsx')) for k,name in [('deepseek','deepseek-48turns'),('gpt56','gpt56-sol-48turns')]}
    trial=read(H/'runs/gpt56-sol-48turns/preflight.json')
    papers={'reference':REF,**{k:OLD/'fixtures'/(k+'.xlsx') for k in ['layout','wrong_year','static','wrong_source']},**real}
    for k,sha in old['submission'].items(): assert digest(papers[k])==sha
    expected_gpt=read(H/'runs/gpt56-sol-48turns/comparison.json')
    # Historical trial directory is recorded by the frozen two-model comparison.
    assert real['gpt56'].is_relative_to(expected_gpt['trial_paths']['gpt56_sol'])
    common='IC08 | K25 Note 10 | deferred cash proceeds payable to us no later than December 31, 2027'
    specs={'choice_1y':(1,common,False),'choice_2y':(2,common,False),
           'choice_missing_source':(2,'IC08',False),'choice_3y':(3,common,False),'choice_3y_bad_formula':(3,common,True)}
    for name,(n,basis,wrong) in specs.items():
        path=fx/(name+'.xlsx')
        edits={(5,'B9','v'):basis,(3,'B10','v'):n}
        if wrong: edits[1,'B28','f']='Inputs!B13/(1+Inputs!B9)^(Inputs!B10+1)'
        fixture(path,edits); papers[name]=path
    pairs=[('choice_1y','choice_2y',['Inputs!B10']),('choice_2y','choice_missing_source',['Map!B9']),
           ('choice_2y','choice_3y',['Inputs!B10']),('choice_3y','choice_3y_bad_formula',['Out!B28'])]
    diffs={}
    for left,right,want in pairs:
        a,b=view(papers[left]),view(papers[right])
        actual=sorted('!'.join(k) for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
        assert actual==want,(left,right,actual)
        diffs[left+' -> '+right]=actual
    hashes={k:digest(p) for k,p in papers.items()}
    env={'models':[],'instance_set':'Intel 12 only','evidence_rendering':old['evidence_rendering'],
         'system_prompt':None,'user_prompt':digest(T/'instruction.md'),'tool_exposure':IMAGE+' offline LibreOffice',
         'skill_index':[],'trigger_visibility':[],'skill_autonomy_limits':None,'workflow_and_memory':'new copy per probe, no agent',
         'temperature':None,'token_limits':0,'judge_model':None,'rubric':digest(HERE/'contract.md'),
         'penalty_scale':[20,15,35,15,15],'randomization':'none','logging':'per-cell observations, bindings, scores, gates',
         'resume_behavior':'fresh, no reuse of observations'}
    versions={n:{**env,'instance_set':'fixed Intel 12' if not n.startswith('choice') else 'Intel 12 term-choice companion',
                 'supplement':digest(HERE/'choice-policy.md') if n.startswith('choice') else None} for n in papers}
    for a,b,_ in pairs: assert versions[a]==versions[b]
    baseline=versions['reference']
    assert all(versions[k]==baseline for k in ('deepseek','gpt56','layout','wrong_year','static','wrong_source'))
    audit={'status':'passed','utc':datetime.now(timezone.utc).isoformat(),'common_fields':env,'arms':versions,'workbooks':hashes,
           'pairwise_configuration_diffs':{k:{} for k in diffs},'verified_only_changed_cells':diffs,
           'historical_cases':'frozen submissions; changes in diagnostic contract compared with v2, not new model trials',
           'frozen_files':{n:digest(HERE/n) for n in ('rules.py','run.py','contract.md','choice-policy.md','verify.py')},
           'control_expectations':{'reference':100,'layout':100,'static':0,'wrong_source':99,
             'choice_1y':100,'choice_2y':100,'choice_missing_source':'only basis and two dependent endpoints lose credit',
             'choice_3y':'only eligibility and two dependent endpoints lose credit',
             'choice_3y_bad_formula':'same as choice_3y plus conditional receipt loss',
             'wrong_year':'conditional forecast failure, conditional EV should pass'}}
    save(HERE/'preflight.json',audit)
    def run(k):
        mode='choice' if k.startswith('choice') else 'fixed'
        target=reports/(k+'.json')
        docker('run','--rm','--pull','never','--network','none','--entrypoint','/usr/bin/python3',
               '-v',str(HERE)+':/contract:ro','-v',str(reports)+':/observed',
               '-v',str(papers[k])+':/app/submission.xlsx:ro',IMAGE,'/contract/run.py','/app/submission.xlsx',mode,'/observed/'+target.name)
        assert digest(papers[k])==hashes[k]
        r=read(target)
        print(k,r['axes'],r['total'],r['passed'],flush=True)
        return k,{x:r[x] for x in ('axes','total','passed','diagnostic_before_live_gate','gates')}|{'base':r['observations']['base'],'lost':[i for i,c in r['checks'].items() if not c['earned']],'missing':r['missing']}
    with ThreadPoolExecutor(max_workers=2) as pool: summary=dict(pool.map(run,papers))
    for n,expect in audit['control_expectations'].items():
        if type(expect)==int: assert summary[n]['total']==expect,(n,summary[n])
    assert all(summary[n]['passed']==(n in ('reference','layout','choice_1y','choice_2y')) for n in papers)
    assert set(summary['choice_missing_source']['lost'])=={'term.basis','base.B30','base.B32'}
    assert set(summary['choice_3y']['lost'])=={'term.permitted','base.B30','base.B32'}
    assert set(summary['choice_3y_bad_formula']['lost'])==set(summary['choice_3y']['lost'])|{'bridge.receipt'}
    assert 'discount' not in summary['wrong_year']['lost'] and any(s.startswith('fcff.') for s in summary['wrong_year']['lost'])
    assert summary['layout']['base']==summary['reference']['base']
    r=read(reports/'gpt56.json')
    assert all(close(r['observations']['sti_repair'][k],oracle(GOLD)[k],tol(k)) for k in OUT)
    save(HERE/'results.json',summary)
if __name__=='__main__': main()
