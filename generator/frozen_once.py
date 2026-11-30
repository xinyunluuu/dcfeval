"""Lock one published set before paying, then allow at most one trial per job."""
import argparse
import concurrent.futures
import getpass
import os
from pathlib import Path
import shutil
import threading
import tomllib
from harbor.models.task.task import Task
from run_suite import ROOT, ENV, ROUTES, cli, hashes, j, now, run, save, sha, trials, validated_config

FO = ROOT/'冻结实测'
LOCK = FO/'preflight.json'
SOURCES = {'v3':ROOT/'release-v3/DCFEval','revision':ROOT/'证据更新实验/RevisionEval'}
AUDITS = {'v3':ROOT/'release-v3/paired-3-4-6-8-9-10-preflight.json','revision':ROOT/'证据更新实验/frontier-preflight.json'}
ORACLES = {'v3':ROOT/'release-v3/jobs/oracle-reviewed','revision':ROOT/'证据更新实验/jobs/oracle-revision'}

def preflight():
    if LOCK.exists():
        return check()
    FO.mkdir(exist_ok=True)
    full={}; pending={}; checks={}; img={}; settings={}
    for family,source in SOURCES.items():
        a=j(AUDITS[family]); settings[family]=a['field_by_field']
        receipts={j(p)['task_name']:j(p) for p in ORACLES[family].glob('*/result.json')}
        for job,old in a['commands'].items():
            name=old[old.index('--include-task-name')+1]; role=job.split('-')[1]
            src=source/name; dst=FO/'tasks'/family/name
            digest=Task(src).checksum; oracle=receipts[name]
            assert digest==oracle['task_checksum'] and oracle['verifier_result']['rewards']['reward']==1
            if not dst.exists():shutil.copytree(src,dst)
            assert hashes(dst)==hashes(src) and Task(dst).checksum==digest
            full[family+'/'+name]=hashes(dst);checks[name]=digest
            cfg=tomllib.loads((dst/'task.toml').read_text())
            for tag in (cfg['environment']['docker_image'], cfg['verifier']['environment']['docker_image']):
                img[tag]=cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()
                assert img[tag]==settings[family]['images'][tag]
            args=list(old);args[args.index('-p')+1]=str(dst.parent)
            config,diff=validated_config(role,args)
            assert config['agents']==a['configs'][job]['agents'] and config['retry']['max_retries']==0 and config['n_attempts']==1
            assert not (ROOT/'runs'/job).exists()
            pending[job]=dict(name=name,family=family,role=role,command=args,config=config,diff=diff)
    assert len(full)==12 and len(pending)==24
    for item in full:
        fam,name=item.split('/'); left,right=[pending[fam+'-'+m+'-'+name]['config'] for m in ROUTES]
        assert {k for k in left if left[k]!=right[k]}=={'agents','job_name'}
    save(LOCK,dict(time=now(),intended='Each frozen task compares two archived provider profiles. Within each Disney pair only the explicit update instruction varies. Analyze cohorts separately.', fields=settings, task_files=full, checksums=checks, images=img, jobs=pending,source_preflights={k:sha(v) for k,v in AUDITS.items()},execution='At most two isolated simultaneous trials, one per provider. Same host and limits. No resubmission after an attempt. API failure separately identified. Archive every artifact and retain historical cohort.'))
    for p in (FO/'tasks').rglob('*'):
        if p.is_file():p.chmod(0o444)
    LOCK.chmod(0o444)
    return check()

def check():
    a=j(LOCK)
    for rel,known in a['task_files'].items():assert hashes(FO/'tasks'/rel)==known,rel
    for tag,value in a['images'].items():assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==value
    return a

def execute():
    a=check()
    keys={role:(os.environ.get(var) or getpass.getpass(role+' key: ')) for role,var in [('ds','DEEPSEEK_API_KEY'),('gpt','SHUBIAOBIAO_API_KEY')]}
    assert all(keys.values())
    print('One-shot run active',flush=True)
    def worker(role):
        outcomes={}
        for job,rec in sorted(a['jobs'].items(),key=lambda kv:(kv[1]['name'],kv[0])):
            if rec['role']!=role:continue
            name=rec['name'];dst=FO/'tasks'/rec['family']/name
            assert hashes(dst)==a['task_files'][rec['family']+'/'+name]
            var=rec['config']['agents'][0]['model_api_key_name']
            intent=FO/'attempts'/(job+'.json')
            intent.parent.mkdir(exist_ok=True)
            try:
                with intent.open('x') as f:f.write('{"started_utc":"'+now()+'"}\n')
            except FileExistsError:
                records=trials(job)
                if not records:raise RuntimeError('Attempt already reserved, no completed receipt: '+job)
            else:
                records=run(rec['command'],job,{**ENV,var:keys[role]},keys[role])
            r=records[name];assert r['checksum']==a['checksums'][name]
            p=ROOT/r['path']; data=j(p/'result.json');err=data.get('exception_info') or {}
            r['workbook']=sha(p/'artifacts/app/output.xlsx') if (p/'artifacts/app/output.xlsx').exists() else None
            r['trajectory']=sha(p/'agent/trajectory.json') if (p/'agent/trajectory.json').exists() else None
            outcomes[job]=r;save(FO/(role+'-results.json'),outcomes)
            why=(str(err.get('exception_type',''))+' '+str(err.get('exception_message',''))).lower()
            provider=any(s in why for s in ('authentication','modelnotfound','insufficient','payment required','invalid api key','ratelimit','connection error','serviceunavailable','model is not available','permissiondenied'))
            if provider:
                print('Provider blocked:',role,job,flush=True);break
        return len(outcomes)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(worker,m) for m in ROUTES]
        for f in concurrent.futures.as_completed(futures):print('provider finished:',f.result(),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',action='store_true');args=p.parse_args()
    if args.run:execute()
    else:
        a=preflight();print('Frozen',len(a['jobs']),'jobs.')
