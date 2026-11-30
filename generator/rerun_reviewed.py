"""Preflight a paired frontier run on explicitly selected new-release prompts."""
import argparse
import getpass
import os
import subprocess
import tomllib
from run_suite import ROOT,H,ENV,ROUTES,j,sha,hashes,cli,cmd,save,now,validated_config,run,trials
from reviewed_release import OUT,D

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--tasks',nargs='+',type=int,default=[3,4,6,8,9,10])
    parser.add_argument('--run',action='store_true',help='Launch paid requests after verifying the audit')
    opt=parser.parse_args()
    if len(set(opt.tasks))!=len(opt.tasks) or not set(opt.tasks)<=set(range(1,13)):
        parser.error('task IDs must be distinct and between 1 and 12')
    manifest=j(OUT/'manifest.json')
    assert {t.name:hashes(t) for t in D.iterdir()}==manifest['hashes']
    oracle=j(OUT/'oracle-receipts.json')
    assert len(oracle)==12 and all(v['reward']==1 for v in oracle.values())
    controls=j(OUT/'offline/results.json')
    assert all(v['reward']==v['expected'] for v in controls.values() if v['expected'] is not None)
    checksums={j(p)['task_name']:j(p)['task_checksum'] for p in (OUT/'jobs/oracle-reviewed').glob('*/result.json')}
    original=j(ROOT/'audits/paid.json')
    packages=cli([H.parent/'python','-c',"import importlib.metadata as m; print(m.version('harbor'),m.version('litellm'))"]).strip()
    assert packages==original['versions']
    pkg=H.parents[1]/'lib/python3.12/site-packages/harbor/agents/terminus_2'
    for rel,digest in original['original_templates'].items():assert sha(pkg/rel)==digest
    commands={};configs={};diffs={};images={}
    for n in opt.tasks:
        task=next(D.glob(f'q{n:02}-*')) if n<12 else D/'intel-altera-v2'
        cfg=tomllib.loads((task/'task.toml').read_text())
        for role,tag in [('agent',cfg['environment']['docker_image']),('verifier',cfg['verifier']['environment']['docker_image'])]:
            image=cli(['docker','image','inspect',tag,'--format','{{.Id}}']).strip()
            expected=manifest['images'].get(tag,original['images'][task.name][role][1])
            assert image==expected
            images[tag]=image
        for model in ROUTES:
            job='v3-'+model+'-'+task.name
            args=cmd(model,job,task.name);args[args.index('-p')+1]=str(D)
            commands[job]=args
            configs[job],diffs[job]=validated_config(model,args)
        ds,gpt=[configs['v3-'+m+'-'+task.name] for m in ROUTES]
        assert {k for k in ds if ds[k]!=gpt[k]} <= {'agents','job_name'}
    fields=dict(original['field_by_field'])
    fields.update(instance_set=opt.tasks,user_prompt={t:fs.get('instruction.md') for t,fs in manifest['hashes'].items()},
       evidence_rendering={t:{k:v for k,v in fs.items() if k.startswith('environment/materials/')} for t,fs in manifest['hashes'].items()},
       rubric='v3 verifier; see task file hashes and Q05 pilot source in manifest',images=images,
       penalty_scale='five diagnostic axes/100, binary strict reward; see v3 scoring notes',resume_behavior='skip only verified completed jobs, never overwrite')
    save(OUT/('paired-'+'-'.join(map(str,opt.tasks))+'-preflight.json'),dict(utc=now(),status='passed',field_by_field=fields,
       question='Compare the two archived provider profiles on identical v3 tasks. v1/v3 differences are not model improvements.',
       source=sha(OUT/'manifest.json'),configs=configs,commands=commands,diff_vs_historical=diffs))
    if not opt.run:
        print('Preflight passed. No model calls.');return
    keys={}
    completed={}
    (ROOT/'runs').mkdir(exist_ok=True)
    for job,args in commands.items():
        model=job.split('-')[1];var=configs[job]['agents'][0]['model_api_key_name']
        if (ROOT/'runs'/job).exists():
            saved=trials(job)
            assert len(saved)==1 and all(v['reward'] in (0,1) and not v['error'] for v in saved.values())
            assert all(rec['checksum']==checksums[task_id] for task_id,rec in saved.items())
            completed[job]=saved
            continue
        if model not in keys:keys[model]=os.environ.get(var) or getpass.getpass(var+' (hidden): ')
        r=run(args,job,{**ENV,var:keys[model]},keys[model])
        assert all(v['reward'] in (0,1) and not v['error'] for v in r.values()),job
        completed[job]=r
    summary={}
    for job,records in completed.items():
        record=next(iter(records.values()))
        card=j(ROOT/record['path']/'verifier/scorecard.json')
        summary[job]=dict(reward=record['reward'],diagnostic=card.get('total',card.get('score')),receipt=record['path'])
    save(OUT/('frontier-'+'-'.join(map(str,opt.tasks))+'.json'),summary)
if __name__=='__main__':main()
