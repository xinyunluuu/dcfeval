"""Build the reviewed task set from a release-2 or procedurally generated directory."""
import argparse
import json
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path
from cloud_upgrade import configure
from prompt_policy import revised_instruction
from verifier_evidence import apply_evidence
from run_suite import ROOT,ENV,H,hashes,j,save,sha,cli,now,validated_config

OUT=ROOT/'release-v3'
D=OUT/'DCFEval'
G=ROOT/'generator'
BASE=ROOT/'regrade-final/DCFEval'
if not BASE.is_dir():
    BASE=ROOT/'DCFEval'
def stage(source,seed,output=OUT):
    OUT=output
    D=OUT/'DCFEval'
    OUT.mkdir(exist_ok=True,parents=True)
    shutil.copytree(source,D,dirs_exist_ok=True)
    images={}
    for t in sorted(D.iterdir()):
        # Restore from the chosen input before repeating an upgrade.
        if t.name.startswith('q'):
            n=int(t.name[1:3])
            f=t/'instruction.md'
            f.write_text(revised_instruction(n,f.read_text()))
        truth=t/'tests/truth.json'
        roles=[]
        if truth.exists():
            d=j(truth)
            if d['doc']=='INT25':
                d['facts']['shares']['equiv']=sorted(set([*d['facts']['shares']['equiv'],4883]))
            apply_evidence(d,t)
            save(truth,d)
            shutil.copy2(G/'reviewed_grader.py',t/'tests/grade.py')
            roles.append('verifier')
        if t.name.startswith('q05'):
            shutil.copy2(G/'reviewed_pilot.py',t/'tests/pilot.py')
            roles.append('verifier')
        if t.name.startswith('q04'):
            summary=configure(t,seed)
            save(OUT/'q04-instance.json',summary)
            dep=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
            with tempfile.TemporaryDirectory() as tmp:
                where=Path(tmp)
                (where/'node_modules').symlink_to(dep/'node/node_modules',target_is_directory=True)
                shutil.copy2(G/'workbook.mjs',where/'workbook.mjs')
                subprocess.run([dep/'node/bin/node',where/'workbook.mjs',t],check=True)
            (t/'solution/reference.xlsx.inspect.ndjson').unlink(missing_ok=True)
            roles.append('agent')
        if 'agent' not in roles and hashes(t/'environment')!=hashes(BASE/t.name/'environment'):
            roles.append('agent')
        if roles:
            config=t/'task.toml';conf=tomllib.loads(config.read_text());text=config.read_text()
            for role in roles:
                old=(conf['environment'] if role=='agent' else conf['verifier']['environment'])['docker_image']
                folder=t/('environment' if role=='agent' else 'tests')
                import hashlib
                digest=hashlib.sha256(json.dumps(hashes(folder),sort_keys=True).encode()).hexdigest()[:12]
                tag=f'dcf-harbor-{role}:reviewed-{t.name}-{digest}'
                text=text.replace(old,tag)
                subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,folder],env=ENV,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                images[tag]=cli(['docker','image','inspect',tag,'--format','{{.Id}}']).strip()
            config.write_text(text)
    orig={t.name:hashes(t) for t in BASE.iterdir()}
    new={t.name:hashes(t) for t in D.iterdir()}
    assert new.keys()==orig.keys()
    diffs={t:{p:[orig[t].get(p),new[t].get(p)] for p in sorted(orig[t].keys()|new[t].keys()) if orig[t].get(p)!=new[t].get(p)} for t in new}
    save(OUT/'manifest.json',dict(seed=seed,hashes=new,files_changed_vs_v1=diffs,images=images))

def oracle():
    args=[str(H),'run','-p',str(D),'-e','docker','-o',str(OUT/'jobs'),'--job-name','oracle-reviewed','-a','oracle','-n','1','-k','1','-r','0','--no-force-build']
    conf,diff=validated_config('oracle',args)
    src=j(ROOT/'audits/oracle.json');manifest=j(OUT/'manifest.json')
    fields=dict(src['field_by_field']);fields.update(user_prompt={t:fs['instruction.md'] for t,fs in manifest['hashes'].items()},
       evidence_rendering={t:{k:v for k,v in fs.items() if k.startswith('environment/materials/')} for t,fs in manifest['hashes'].items()},
       rubric={t:fs['tests/grade.py'] for t,fs in manifest['hashes'].items()},images=manifest['images'],
       logging='independent v3 receipts',resume_behavior='one fresh oracle per task')
    save(OUT/'oracle-preflight.json',dict(utc=now(),field_by_field=fields,config=conf,diff=diff,
         question='Self-consistency of the complete new release; not a model comparison.',version_diffs=manifest['files_changed_vs_v1'],command=args,model_api_calls=0))
    with (OUT/'oracle.log').open('w') as log:subprocess.run(args,env=ENV,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
    receipts={}
    for p in (OUT/'jobs/oracle-reviewed').glob('*/result.json'):
        r=j(p);assert not r['exception_info'] and r['verifier_result']['rewards']['reward']==1,(r['task_name'],r['verifier_result'])
        receipts[r['task_name']]={'reward':1.0,'sha256':sha(p)}
    assert set(receipts)==set(manifest['hashes'])
    save(OUT/'oracle-receipts.json',receipts)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--source',type=Path,default=BASE);ap.add_argument('--seed',type=int,default=260511);ap.add_argument('--oracle',action='store_true');a=ap.parse_args()
    stage(a.source,a.seed)
    if a.oracle:oracle()
