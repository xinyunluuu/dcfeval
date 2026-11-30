"""Build the published A/B environments, record the preflight, then verify Oracle and controls."""
import argparse
import subprocess
import sys
import tomllib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_suite import ROOT,H,ENV,validated_config,sha,hashes,save,j,now,cli

def verify(root):
    tasks=root/'RevisionEval';evidence={};changes={};tags={};negative={}
    for pair in j(root/'pairs.json'):
        i=pair['pair'];a,b=[tasks/f'dis-rev-{i:02}-{arm}' for arm in 'ab']
        old,new=hashes(a),hashes(b)
        assert old.keys()==new.keys()
        assert [k for k in old if old[k]!=new[k]]==['instruction.md']
        assert (a/'instruction.md').read_text().startswith((b/'instruction.md').read_text())
        changes[str(i)]=[old['instruction.md'],new['instruction.md']]
        assert sha(a/'environment/materials/approved.xlsx')==sha(ROOT/'release-v3/DCFEval/q05-disney/solution/reference.xlsx')
        evidence[str(i)]=hashes(a/'environment/materials')
        cfg=tomllib.loads((a/'task.toml').read_text())
        for tag,folder in [(cfg['environment']['docker_image'],a/'environment'),(cfg['verifier']['environment']['docker_image'],a/'tests')]:
            subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,folder],env=ENV,capture_output=True,check=True)
            tags[tag]=cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()
        for mode in ('bad-cite','bad-input'):
            negative[f'{i}-{mode}']=sha(root/'controls'/f'{i}-{mode}.xlsx')
    args=[str(H),'run','-p',str(tasks),'-a','oracle','-e','docker','-o',str(root/'jobs'),'--job-name','oracle-revision','-n','1','-k','1','-r','0','--no-force-build']
    conf,diff=validated_config('oracle',args)
    fields=dict(j(ROOT/'audits/oracle.json')['field_by_field'])
    fields.update(instance_set=sorted(t.name for t in tasks.iterdir()),evidence_rendering=evidence,user_prompt=changes,
       models=['local Oracle'],tool_exposure='network-disabled Docker, separate verifier, same approved workbook',images=tags,
       rubric=sha(next(tasks.iterdir())/'tests/grade.py'),penalty_scale='all ten checks required; diagnostics per check',temperature=None,token_limits=0,judge_model=None,
       randomization=j(root/'pairs.json')[0]['seed'],logging='Harbor receipts and per-check scorecards',resume_behavior='one fresh trial per task; preserve completed job')
    save(root/'preflight.json',{'utc':now(),'field_by_field':fields,'config':conf,'diff_vs_oracle_control':diff,'paired_variable':'A additionally receives the explicit update instruction','pairs':changes,'controls':negative,'control_contrasts':'same grader + same reference; only cited row or applied input edits changed','command':args,'model_api_calls':0})
    job=root/'jobs/oracle-revision'
    if not job.exists():
        with (root/'oracle.log').open('w') as f:subprocess.run(args,env=ENV,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True)
    result={}
    for p in job.glob('*/result.json'):
        d=j(p);sc=j(p.parent/'verifier/scorecard.json')
        result[d['task_name']]=dict(reward=sc['reward'],checks=sc.get('checks'),error=d['exception_info'])
    save(root/'oracle-results.json',result)
    assert len(result)==6 and all(r['reward']==1 and not r['error'] for r in result.values()),result
    controls={}
    for name in negative:
        i,mode=name.split('-',1);task=tasks/f'dis-rev-{int(i):02}-b'
        tag=tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
        folder=root/'control-results'/name;folder.mkdir(parents=True,exist_ok=True)
        subprocess.run(['docker','run','--rm','--pull','never','--network','none','--entrypoint','/bin/bash','-v',str(folder)+':/logs/verifier','-v',str(root/'controls'/f'{name}.xlsx')+':/app/output.xlsx:ro',tags[tag],'/tests/test.sh'],env=ENV,check=True)
        d=j(folder/'scorecard.json');controls[name]=d
        assert d['reward']==0 and d['checks']['decision']
        if mode=='bad-cite':assert [k for k,passed in d['checks'].items() if not passed]==['evidence_ids']
        else:assert not d['checks']['changed_fields'] and d['checks']['evidence_ids'] and d['checks']['conditional_dcf']
    save(root/'negative-results.json',controls)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=ROOT/'证据更新实验')
    verify(p.parse_args().output.resolve())
