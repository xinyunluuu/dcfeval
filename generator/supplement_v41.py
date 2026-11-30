"""Run Q04/Q10 from the published v4.1 release once per archived model profile."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import copy
import getpass
import os
from pathlib import Path
import shutil
import tomllib

from harbor.models.task.task import Task
from run_suite import ENV, H, ROOT, ROUTES, cli, hashes, j, now, run, save, sha, trials, validated_config

RELEASE = ROOT/'release-v4.1'
OUT = RELEASE/'frontier'
FROZEN = ROOT/'冻结实测'
NAMES = ('q04-ms24','q10-int25')


def preflight():
    lock = OUT/'preflight.json'
    if lock.exists():
        return verify()
    prior = j(FROZEN/'preflight.json')
    history = j(ROOT/'audits/paid.json')
    template_dir = H.parents[1]/'lib/python3.12/site-packages/harbor/agents/terminus_2'
    versions = cli([H.parent/'python','-c',"import importlib.metadata as m;print(m.version('harbor'),m.version('litellm'))"]).strip()
    assert versions==history['versions']
    assert all(sha(template_dir/name)==digest for name,digest in history['original_templates'].items())
    published = j(RELEASE/'manifest.json')['hashes']
    oracle = j(RELEASE/'oracle-receipts.json')
    controlled = j(RELEASE/'preflight.json')
    controls = j(RELEASE/'controls/results.json')
    assert len(controls)==30 and all(row['expected']==row['reward'] for row in controls.values())
    jobs, draws, images, diffs, changes = {}, {}, {}, {}, {}
    for name in NAMES:
        source, dest = RELEASE/'DCFEval'/name, OUT/'tasks'/name
        old = FROZEN/'tasks/v3'/name
        oracle_path = RELEASE/oracle[name]['path']
        assert sha(oracle_path)==oracle[name]['sha256'] and oracle[name]['reward']==1
        assert hashes(source)==published[name] and hashes(old)==prior['task_files']['v3/'+name]
        if not dest.exists():
            shutil.copytree(source,dest)
        assert hashes(dest)==published[name]
        digest = Task(dest).checksum
        receipt = j(oracle_path)
        assert digest==receipt['task_checksum'] and not receipt['exception_info'] and receipt['verifier_result']['rewards']['reward']==1
        draws[name] = {'hashes':published[name],'harbor_checksum':digest,'oracle':sha(oracle_path)}
        before = tomllib.loads((old/'task.toml').read_text())
        after = tomllib.loads((dest/'task.toml').read_text())
        for a,b,role in [(before['environment'],after['environment'],'environment'),
                         (before['verifier']['environment'],after['verifier']['environment'],'tests')]:
            tag = b['docker_image']
            assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==controlled['images'][tag]
            images[tag]=controlled['images'][tag]
            a['docker_image']=tag
            assert (old/role/'docker-compose.yaml').read_bytes()==(dest/role/'docker-compose.yaml').read_bytes()
        assert before==after
        earlier = prior['task_files']['v3/'+name]
        changes[name] = {f:[earlier.get(f),published[name].get(f)] for f in sorted(earlier.keys()|published[name].keys())
                         if earlier.get(f)!=published[name].get(f)}
        for role in ROUTES:
            control_name = f'v3-{role}-{name}'
            record = prior['jobs'][control_name]
            baseline = j(ROOT/'runs'/control_name/'config.json')
            assert baseline==record['config']
            job = f'v41-{role}-{name}'
            assert not (ROOT/'runs'/job).exists() and not (OUT/'attempts'/f'{job}.json').exists()
            cmd = list(record['command'])
            cmd[cmd.index('-p')+1]=str(dest.parent)
            cmd[cmd.index('--job-name')+1]=job
            config,_ = validated_config(role,cmd)
            expected = copy.deepcopy(baseline)
            expected['job_name']=job
            expected['datasets'][0]['path']=str(dest.parent)
            assert config==expected and config['n_attempts']==1 and config['retry']['max_retries']==0
            jobs[job]={'role':role,'task':name,'command':cmd,'config':config,'control':control_name}
            diffs[job]={k:{'before':baseline[k],'after':config[k]} for k in config if config[k]!=baseline[k]}
    fields=dict(prior['fields']['v3'])
    fields.update(instance_set=list(NAMES),user_prompt={n:v['hashes']['instruction.md'] for n,v in draws.items()},
                  evidence_rendering={n:{k:d for k,d in v['hashes'].items() if k.startswith('environment/materials/')} for n,v in draws.items()},
                  rubric={n:{k:d for k,d in v['hashes'].items() if k.startswith('tests/')} for n,v in draws.items()},
                  penalty_scale='Published v4.1 100-point diagnosis and binary strict pass.',
                  logging='One fresh receipt, trajectory and submitted artifact per paid trial.',
                  resume_behavior='Atomic attempt marker, no retry or model resubmission.',
                  randomization='Same frozen v4.1 instances and unchanged provider parameters, one trial per model and task.',images=images)
    assert len(jobs)==4
    save(lock,{'status':'passed','utc':now(),'intended_change':'Instance version and verifier for Q04/Q10. Preserve each provider profile and existing deadlines.',
               'interpretation':'Compare same-v4.1 workbooks by check. v3/v4.1 scores describe different tasks.',
               'field_by_field':fields,'manifest':sha(RELEASE/'manifest.json'),'prior_preflight':sha(FROZEN/'preflight.json'),
               'versions':versions,'system_templates':history['original_templates'],'tasks':draws,'jobs':jobs,
               'config_diffs':diffs,'task_diffs':changes,'images':images})
    for path in (OUT/'tasks').rglob('*'):
        if path.is_file():
            path.chmod(0o444)
    lock.chmod(0o444)
    return verify()


def verify():
    plan=j(OUT/'preflight.json')
    assert plan['status']=='passed' and plan['manifest']==sha(RELEASE/'manifest.json')
    for name,item in plan['tasks'].items():
        assert hashes(OUT/'tasks'/name)==item['hashes']==hashes(RELEASE/'DCFEval'/name)
    for tag,digest in plan['images'].items():
        assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==digest
    return plan


def execute():
    plan=verify()
    variables={'ds':'DEEPSEEK_API_KEY','gpt':'SHUBIAOBIAO_API_KEY'}
    keys={m:os.environ.get(v) or getpass.getpass(m+' key: ') for m,v in variables.items()}
    assert all(keys.values())
    print('Frozen preflight verified. Four one-shot attempts.',flush=True)

    def worker(role):
        for job,trial in plan['jobs'].items():
            if trial['role']!=role:
                continue
            name=trial['task']
            assert hashes(OUT/'tasks'/name)==plan['tasks'][name]['hashes']
            marker=OUT/'attempts'/f'{job}.json'
            marker.parent.mkdir(exist_ok=True)
            try:
                with marker.open('x') as f:
                    f.write('{"started_utc":"'+now()+'"}\n')
            except FileExistsError:
                records=trials(job)
                if not records:
                    raise RuntimeError(f'Existing attempt without a completed receipt: {job}')
            else:
                records=run(trial['command'],job,{**ENV,variables[role]:keys[role]},keys[role])
            assert set(records)=={name}
            receipt=records[name]
            assert receipt['checksum']==plan['tasks'][name]['harbor_checksum']
            saved=ROOT/receipt['path']
            assert j(ROOT/'runs'/job/'config.json')==trial['config']
            targets=['result.json','lock.json','verifier/scorecard.json','agent/trajectory.json','artifacts/app/output.xlsx']
            keep={rel:sha(saved/rel) for rel in targets if (saved/rel).is_file()}
            card=j(saved/'verifier/scorecard.json') if 'verifier/scorecard.json' in keep else {}
            save(OUT/'receipts'/f'{job}.json',{'task':name,'model':role,**receipt,'score':card.get('total'),
                                             'axes':card.get('axes'),'submitted':'artifacts/app/output.xlsx' in keep,'files':keep})
            problem=(j(saved/'result.json').get('exception_info') or {}).get('exception_message','').lower()
            if receipt['error'] and any(word in problem for word in ('invalid api key','insufficient balance','authentication','model not found','payment required')):
                break

    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in [pool.submit(worker,m) for m in ROUTES]:
            result.result()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    options=parser.parse_args()
    if options.run:
        execute()
    else:
        print('Preflight passed for',len(preflight()['jobs']),'trials.',flush=True)
