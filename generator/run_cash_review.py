import json, subprocess, hashlib
from datetime import datetime, timezone
from pathlib import Path
root = Path(__file__).resolve().parents[1]
fo = root/'冻结实测'
out = fo/'现金拆项复核'
out.mkdir(exist_ok=True)
lock = json.loads((fo/'preflight.json').read_text())
rows = json.loads((fo/'results.json').read_text())
tag = next(k for k in lock['images'] if ':reviewed-q09-int25-' in k)
image = lock['images'][tag]
assert subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag],text=True).strip()==image
digest = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
script = root/'generator/recheck_cash_components.py'
task = fo/'tasks/v3/q09-int25'
source = task/'environment/materials/INT25.txt'
assert digest(source)==lock['task_files']['v3/q09-int25']['environment/materials/INT25.txt']
inputs = {}
args=['docker','run','--rm','--network','none','--pull','never','--cpus','2','--memory','4096m','--entrypoint','/usr/bin/python3',
      '-v',str(script)+':/review/check.py:ro','-v',str(source)+':/review/source.txt:ro','-v',str(out)+':/result']
for row in rows:
    if row['task'] != 'q09-int25':
        continue
    base=root/row['receipt']
    inputs[row['model']]=row['files']
    for rel, name in [('artifacts/app/output.xlsx','output.xlsx'),('verifier/scorecard.json','scorecard.json')]:
        p=base/rel
        assert digest(p)==row['files'][rel]
        args += ['-v',str(p)+':/review/'+row['model']+'/'+name+':ro']
args += [image,'/review/check.py']
audit={'utc':datetime.now(timezone.utc).isoformat(),'comparison':'Replay original scoring then evaluate documented aggregate vs. sourced components, each perturbed by +137 million independently.',
 'field_by_field':{'models':'two archived Q09 workbooks; zero model requests','instance_set':['v3-ds-q09-int25','v3-gpt-q09-int25'],
 'evidence_rendering':digest(source),'system_prompt':None,'user_prompt':lock['task_files']['v3/q09-int25']['instruction.md'],
 'tool_exposure':'same pinned verifier and LibreOffice; read-only inputs, disabled networking','skill_index':[],'trigger_visibility':[],
 'skill_autonomy_and_limits':None,'workflow_and_memory':'isolated offline replay','temperature':None,'token_limits':0,'judge_model':None,
 'rubric':'frozen Q09 rubric plus two exact-source component checks and recalculations at unchanged numerical tolerances',
 'penalty_scale':'original 100 points; report independent diagnostic review','randomization':'none; same +137 on each component separately',
 'logging':'two JSON receipts; no external requests','resume_behavior':'no model resubmission'},
 'frozen_preflight':digest(fo/'preflight.json'),'source_sha256':digest(source),'script_sha256':digest(script),'image':image,'archive_hashes':inputs,'command':args}
(out/'preflight.json').write_text(json.dumps(audit,indent=2)+'\n')
subprocess.run(args,check=True,timeout=420)
for row in rows:
    if row['task']=='q09-int25':
        for rel,expected in row['files'].items():
            assert digest(root/row['receipt']/rel)==expected
for model in inputs:
    d=json.loads((out/(model+'.json')).read_text())
    print(model,d,flush=True)
