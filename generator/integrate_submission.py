"""Install the reviewed verifier into the current operating task set and test offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tomllib

from run_suite import ENV, H, ROOT, cli, hashes, j, now, save, sha, validated_config
from verifier_release import OPERATING_AMBIGUITIES, stage

OPERATING = ROOT/'release-v4-final'
DEST = ROOT/'release-v4.1'
VALIDATED = ROOT/'release-v3.1'


def validate(operating=OPERATING, dest=DEST):
    tasks = dest/'DCFEval'
    manifest = j(dest/'manifest.json')
    source_manifest = j(operating/'manifest.json')
    old_tasks = source_manifest['task_hashes']
    current = {t.name:hashes(t) for t in tasks.iterdir()}
    assert current==manifest['hashes'] and len(current)==12
    assert manifest['base_manifest']==sha(operating/'manifest.json')
    images = dict(manifest['images'])
    for name, files in old_tasks.items():
        assert all(current[name][rel]==digest for rel,digest in files.items() if not rel.startswith('tests/') and rel!='task.toml')
        before=tomllib.loads((operating/'DCFEval'/name/'task.toml').read_text())
        after=tomllib.loads((tasks/name/'task.toml').read_text())
        before['verifier']['environment']['docker_image']=after['verifier']['environment']['docker_image']
        assert before==after
        agent=after['environment']['docker_image']
        images[agent]=cli(['docker','image','inspect',agent,'--format','{{.Id}}']).strip()
    for tag,digest in images.items():
        assert digest==cli(['docker','image','inspect',tag,'--format','{{.Id}}']).strip()
    oracle = [str(H),'run','-p',str(tasks),'-e','docker','-o',str(dest/'jobs'),'--job-name','oracle-v4.1',
              '-a','oracle','-n','1','-k','1','-r','0','--no-force-build']
    conf,diff=validated_config('oracle',oracle)
    controls=j(operating/'controls/results.json')
    assert len(controls)==11 and all(r['reward']==r['expected'] for r in controls.values())
    portable=j(VALIDATED/'preflight.json')
    review_result=j(VALIDATED/'results.json')
    assert {k for k,r in review_result.items() if r['kind']=='archive'}=={f'Q{i:02}-{m}' for i in range(1,13) for m in ('ds','gpt')}
    assert sum(r['kind']=='positive' for r in review_result.values())==5
    assert sum(r['kind']=='negative' for r in review_result.values())==14
    assert all(r['expected'] in (None,r['reward']) for r in review_result.values())
    jobs={}
    for label,old in controls.items():
        task=next(n for n in current if label.startswith(n+'-'))
        book=operating/'controls/workbooks'/f'{label}.xlsx'
        assert sha(book)==old['workbook_sha256']
        jobs[label]=(task,book,old['expected'],'operating')
    for label,row in portable['jobs'].items():
        # Current Q02, Q05, Q06, Q07, Q09 and Q11 share the prompt and gold used for these controls.
        if row['kind'] not in ('positive','negative') or row['task'] in ('q04-ms24','q10-int25'):
            continue
        book=Path(row['workbook'])
        assert sha(book)==row['workbook_sha256']
        jobs[label]=(row['task'],book,row['expected'],'representation')
    assert len(jobs)==30
    plan={}
    for label,(name,book,expected,kind) in jobs.items():
        task=tasks/name
        tag=tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
        image=images[tag]
        output=dest/'controls/receipts'/label
        args=['docker','run','--rm','--pull','never','--network','none','--cpus','2','--memory','4096m',
              '-v',str(book)+':/app/output.xlsx:ro','-v',str(output)+':/logs/verifier',
              '--entrypoint','/bin/bash',image,'/tests/test.sh']
        plan[label]=dict(task=name,workbook=str(book),workbook_sha256=sha(book),expected=expected,
                         kind=kind,command=args,receipt=str((output/'scorecard.json').relative_to(dest)))
    fields=dict(models=[],instance_set=sorted(current),evidence_rendering={
        n:{k:v for k,v in f.items() if k.startswith('environment/materials/')} for n,f in current.items()},
        system_prompt=None,user_prompt={n:f['instruction.md'] for n,f in current.items()},
        tool_exposure='local Harbor Oracle and independent Docker LibreOffice controls, no remote models',
        skill_index=[],trigger_visibility=[],skill_autonomy_and_limits=None,workflow_and_memory='fresh local trials',
        temperature=None,token_limits=0,judge_model=None,rubric='verified source and split-input logic on operating v4 tasks',
        penalty_scale='original per-task score and binary gate',randomization=None,
        logging='Oracle and control receipts, hash comparison with prior release',
        resume_behavior='no API or frontier rerun')
    save(dest/'preflight.json',dict(utc=now(),model_api_calls=0,control_manifest=sha(operating/'manifest.json'),
        task_manifest=sha(dest/'manifest.json'),intended_change=manifest['changed'],field_by_field=fields,
        images=images,oracle=oracle,oracle_config=conf,oracle_config_diff=diff,controls=plan,
        oracle_workbooks={n:f['solution/reference.xlsx'] for n,f in current.items()}))

    def run_control(pair):
        name,row=pair
        dst=dest/row['receipt']
        dst.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(row['command'],env=ENV,check=True,timeout=500,stdout=subprocess.DEVNULL)
        card=j(dst)
        assert sha(Path(row['workbook']))==row['workbook_sha256']
        assert card['reward']==row['expected'],(name,card['reward'],row['expected'])
        print('control',name,card['reward'],flush=True)
        return name,{k:row[k] for k in ('expected','kind','workbook_sha256','receipt')}|{'reward':card['reward'],'sha256':sha(dst)}

    with (dest/'oracle.log').open('w') as log:
        with subprocess.Popen(oracle,env=ENV,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT) as proc:
            with ThreadPoolExecutor(max_workers=3) as pool:
                results=dict(pool.map(run_control,plan.items()))
            assert proc.wait(timeout=900)==0
    save(dest/'controls/results.json',results)
    receipts={}
    for p in (dest/'jobs/oracle-v4.1').glob('*/result.json'):
        d=j(p)
        reward=(d.get('verifier_result') or {}).get('rewards',{}).get('reward')
        assert reward==1 and not d.get('exception_info'),(p,reward)
        receipts[d['task_name']]={'reward':reward,'sha256':sha(p),'path':str(p.relative_to(dest))}
    assert set(receipts)==set(current)
    save(dest/'oracle-receipts.json',receipts)
    print('Oracle',len(receipts),'controls',len(results),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',type=Path,default=OPERATING)
    parser.add_argument('--output',type=Path,default=DEST)
    options=parser.parse_args()
    base,output=options.base.resolve(),options.output.resolve()
    stage(output,base,OPERATING_AMBIGUITIES)
    validate(base,output)
