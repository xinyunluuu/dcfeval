"""Validate the paired six-task study. Paid calls require the explicit --run flag."""
import argparse
import getpass
import os
import sys
import tomllib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_suite import ROOT,H,ENV,ROUTES,j,save,sha,hashes,cli,cmd,validated_config,now,run,trials

def main(launch):
    root=ROOT/'证据更新实验';tasks=root/'RevisionEval';aud=j(root/'preflight.json')
    oracle=j(root/'oracle-results.json');wrong=j(root/'negative-results.json')
    assert len(oracle)==len(wrong)==6 and all(r['reward']==1 for r in oracle.values()) and all(r['reward']==0 for r in wrong.values())
    original=j(ROOT/'audits/paid.json')
    assert cli([H.parent/'python','-c',"import importlib.metadata as m; print(m.version('harbor'),m.version('litellm'))"]).strip()==original['versions']
    pkg=H.parents[1]/'lib/python3.12/site-packages/harbor/agents/terminus_2'
    for rel,digest in original['original_templates'].items():assert sha(pkg/rel)==digest
    checksums={j(p)['task_name']:j(p)['task_checksum'] for p in (root/'jobs/oracle-revision').glob('*/result.json')}
    commands={};configs={};diffs={}
    for t in sorted(tasks.iterdir()):
        _,_,i,arm=t.name.split('-')
        assert sha(t/'instruction.md')==aud['pairs'][str(int(i))]['ab'.index(arm)]
        assert hashes(t/'environment/materials')==aud['field_by_field']['evidence_rendering'][str(int(i))]
        cfg=tomllib.loads((t/'task.toml').read_text())
        for tag in [cfg['environment']['docker_image'],cfg['verifier']['environment']['docker_image']]:
            assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==aud['field_by_field']['images'][tag]
        for m in ROUTES:
            job='revision-'+m+'-'+t.name;args=cmd(m,job,t.name)
            args[args.index('-p')+1]=str(tasks);commands[job]=args
            configs[job],diffs[job]=validated_config(m,args)
    fields=dict(original['field_by_field'])
    for key in ('images','instance_set','evidence_rendering','user_prompt','rubric','penalty_scale','randomization'):
        fields[key]=aud['field_by_field'][key]
    save(root/'frontier-preflight.json',dict(utc=now(),field_by_field=fields,control='Within the same model and pair only arm A supplies the direct instruction; analyze model arms separately.',commands=commands,configs=configs,diffs=diffs,oracle=sha(root/'oracle-results.json')))
    if not launch:
        print('Preflight passed; no model requests.');return
    keys={};summary={}
    for job,args in commands.items():
        m=job.split('-')[1];var=configs[job]['agents'][0]['model_api_key_name']
        if (ROOT/'runs'/job).exists():
            result=trials(job)
        else:
            if m not in keys:keys[m]=os.environ.get(var) or getpass.getpass(var+' (hidden): ')
            result=run(args,job,{**ENV,var:keys[m]},keys[m])
        assert len(result)==1
        task,receipt=next(iter(result.items()))
        assert receipt['checksum']==checksums[task] and receipt['reward'] in (0,1) and not receipt['error']
        card=j(ROOT/receipt['path']/'verifier/scorecard.json')
        summary[job]={'reward':receipt['reward'],'checks':card.get('checks'),'receipt':receipt['path']}
        save(root/'frontier-results.json',summary)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',action='store_true')
    main(p.parse_args().run)
