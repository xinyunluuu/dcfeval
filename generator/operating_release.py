"""Build v4 from the frozen v3 tasks and qualify it with local, model-free Harbor runs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import tomllib

from operating_evidence import configure
from operating_formats import install_contract
from reviewed_grader import project, value
from run_suite import ENV, H, ROOT, cli, hashes, j, now, save, sha, validated_config
from verifier_release import OPERATING_AMBIGUITIES, install_verifier


HERE = Path(__file__).resolve().parent
DEPENDENCIES = Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
CHANGED = {'q04-ms24', 'q10-int25'}


def workbooks(tasks):
    with TemporaryDirectory() as temporary:
        where = Path(temporary)
        (where/'node_modules').symlink_to(DEPENDENCIES/'node/node_modules',target_is_directory=True)
        script = where/'workbook.mjs'
        shutil.copy2(HERE/'workbook.mjs',script)
        subprocess.run([DEPENDENCIES/'node/bin/node',script,*tasks],env=ENV,check=True)


def stage(source, dest, seed):
    tasks = dest/'DCFEval'
    shutil.copytree(source,tasks)
    instances = {}
    for name in sorted(CHANGED):
        task = tasks/name
        instances[name] = configure(task,seed)
        truth = task/'tests/truth.json'
        spec = j(truth)
        install_contract(task,spec)
        save(truth,spec)
        file = task/'task.toml'
        conf = file.read_text()
        folder = task/'environment'
        old = tomllib.loads(conf)['environment']['docker_image']
        fingerprint = sha256(json.dumps(hashes(folder),sort_keys=True).encode()).hexdigest()[:12]
        new = f'dcf-harbor-agent:operating-{name}-{fingerprint}'
        subprocess.run(['docker','build','--network','none','--pull=false','-t',new,folder],env=ENV,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        file.write_text(conf.replace(old,new))
    for task in sorted(tasks.iterdir()):
        install_verifier(task,None if task.name=='q10-int25' else OPERATING_AMBIGUITIES.get(task.name))
    workbooks([tasks/name for name in sorted(CHANGED)])
    before = {t.name:hashes(t) for t in source.iterdir() if t.is_dir()}
    after = {t.name:hashes(t) for t in tasks.iterdir() if t.is_dir()}
    assert len(before)==12 and before.keys()==after.keys()
    diffs = {name:{f:[before[name].get(f),after[name].get(f)] for f in sorted(before[name].keys()|after[name].keys()) if before[name].get(f)!=after[name].get(f)} for name in sorted(after)}
    assert {name for name,diff in diffs.items() if set(diff)-{'task.toml','tests/grade.py','tests/pilot.py','tests/truth.json'}}==CHANGED
    save(dest/'manifest.json',{'seed':seed,'baseline':'v3','instances':instances,'task_hashes':after,'diff_vs_v3':diffs})


def controls(dest):
    plans = {
        'q04-ms24': [
            ('upper-renewal-rate',1,'legal upper endpoint',lambda d: d['ic'].update(renew_rate=project(d,value(d))['choice_max'])),
            ('double-count-backlog',0,'backlog included twice',lambda d: change_node(d,'cloudrev1',lambda e:e.replace('backlog_y1+', '2*backlog_y1+'))),
            ('ignore-delivery-limit',0,'qualified demand is booked without the supply constraint',lambda d: change_node(d,'cloudrev1',lambda e:'backlog_y1+renewal_pool*renew_rate+new_pipeline*new_conversion')),
            ('wrong-renewal-evidence',0,'valid rate with an ineligible government contract cohort',lambda d:d['bounded_choice'].update(citations=['OPS:R01','OPS:R03'])),
            ('extrapolate-history',0,'prior-year growth substitutes for order evidence',lambda d: change_node(d,'cloudrev1',lambda e:'cloud*(cloud/87907)')),
        ],
        'q10-int25': [
            ('upper-replacement-cycle',1,'legal upper endpoint',lambda d:d['ic'].update(renewal_cycle=project(d,value(d))['choice_max'])),
            ('maintenance-equals-depreciation',0,'replaces cash outlay with book depreciation',lambda d:change_node(d,'maintenance6',lambda e:'IF(cert>0,dep6,0)')),
            ('depreciation-waits-for-certification',0,'delays depreciation until certification',lambda d:change_node(d,'dep2',lambda e:f'IF(cert>2,0,{e})')),
            ('ignore-failed-certification-disposal',0,'omits net disposal proceeds only under failure',lambda d:change_node(d,'adj3',lambda e:e.replace('+IF(cert==0,IF(3==disposal_year,disposal_net,0),0)',''))),
            ('hardcode-disposal-year',0,'keeps the initial disposal date in both depreciation and cash flow when failure is probed',lambda d: freeze_disposal(d,'disposal_year')),
            ('hardcode-disposal-proceeds',0,'ignores the revised net proceeds when failure is probed',lambda d: freeze_disposal(d,'disposal_net')),
        ],
    }
    root=dest/'controls'
    fixtures={}
    with TemporaryDirectory() as temporary:
        work=Path(temporary)
        variants=[]
        for task, cases in plans.items():
            t=dest/'DCFEval'/task
            base=j(t/'tests/truth.json')
            image=tomllib.loads((t/'task.toml').read_text())['verifier']['environment']['docker_image']
            for name, reward, intervention, edit in cases:
                variant=work/f'{task}-{name}'
                variant.mkdir()
                (variant/'solution').mkdir()
                spec=deepcopy(base)
                edit(spec)
                assert spec!=base,(task,name)
                save(variant/'tests/truth.json',spec)
                variants.append(variant)
                fixtures[variant.name]=(image,reward,intervention,variant)
        workbooks(variants)
        results={}
        for name,(image,reward,intervention,variant) in fixtures.items():
            workbook=root/'workbooks'/f'{name}.xlsx'
            workbook.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(variant/'solution/reference.xlsx',workbook)
            results[name]={'image':image,'expected':reward,'change':intervention,'workbook_sha256':sha(workbook)}
    return results


def change_node(spec,name,edit):
    row=next(row for row in spec['nodes'] if row[0]==name)
    changed=edit(row[1])
    assert changed!=row[1], name
    row[1]=changed


def freeze_disposal(spec, key):
    literal = str(spec['ic'][key])
    for node in spec['nodes']:
        node[1] = node[1].replace(key, literal)


def validate(source, dest):
    jobs=dest/'jobs'
    tasks=dest/'DCFEval'
    manifest=j(dest/'manifest.json')
    oracle=[str(H),'run','-p',str(tasks),'-e','docker','-o',str(jobs),'--job-name','oracle-v4','-a','oracle','-n','1','-k','1','-r','0','--no-force-build']
    config,diff=validated_config('oracle',oracle)
    fixtures=controls(dest)
    images={}
    for name, files in manifest['task_hashes'].items():
        task=tasks/name
        assert hashes(task)==files
        conf=tomllib.loads((task/'task.toml').read_text())
        prior=tomllib.loads((source/name/'task.toml').read_text())
        for role,section in [('agent','environment'),('verifier','tests')]:
            settings=conf['environment'] if role=='agent' else conf['verifier']['environment']
            current=settings['docker_image']
            previous=(prior['environment'] if role=='agent' else prior['verifier']['environment'])['docker_image']
            if current!=previous:
                assert (role=='agent' and name in CHANGED) or (role=='verifier' and name!='intel-altera-v2')
                settings['docker_image']=previous
            images[current]=cli(['docker','image','inspect',current,'--format','{{.Id}}']).strip()
            assert (task/section/'docker-compose.yaml').read_bytes()==(source/name/section/'docker-compose.yaml').read_bytes()
        assert conf==prior, name
    scope={k:{'instruction':v['instruction.md'], 'evidence':{n:x for n,x in v.items() if n.startswith('environment/materials/')},'rubric':{n:x for n,x in v.items() if n.startswith('tests/')}} for k,v in manifest['task_hashes'].items()}
    save(dest/'preflight.json',{
        'status':'passed','utc':now(),'question':'Does each frozen reference pass its verifier, and do intentionally wrong workbooks fail?','control':'v3 local Oracle; v4 reference artifact is control for each workbook fixture',
        'intended_change':manifest['diff_vs_v3'],'run_config':config,'config_diff_vs_oracle':diff,'command':oracle,
        'field_by_field':{'models':[],'instance_set':sorted(scope),'evidence_rendering':{k:v['evidence'] for k,v in scope.items()},
            'system_prompt':None,'user_prompt':{k:v['instruction'] for k,v in scope.items()},
            'tool_exposure':'local Docker Oracle copy and LibreOffice verifier; no LLM service', 'skill_index':[], 'trigger_visibility':[], 'skill_autonomy_and_limits':None,
            'workflow':'fresh isolated trial per task or workbook','memory':None,'temperature':None,'token_limits':0,'judge_model':None,
            'rubric':{k:v['rubric'] for k,v in scope.items()},'penalty_scale':'binary Harbor reward and five diagnostic axes',
            'randomization':{'seed':manifest['seed'],'trials_per_task':1},'logging':'separate Oracle and mutation receipts','resume_behavior':'fresh runs, no retry',
            'images':images},'control_workbooks':fixtures,'model_api_calls':0})

    def verify_one(item):
        name, spec=item
        root=dest/'controls'
        logs=root/'logs'/name
        logs.mkdir(parents=True)
        workbook=root/'workbooks'/f'{name}.xlsx'
        assert sha(workbook)==spec['workbook_sha256']
        subprocess.run(['docker','run','--rm','--pull','never','--network','none','--entrypoint','/bin/bash',
            '-v',f'{workbook}:/app/output.xlsx:ro','-v',f'{logs}:/logs/verifier',spec['image'],'/tests/test.sh'],env=ENV,check=True)
        score=j(logs/'scorecard.json')
        assert score['reward']==spec['expected'],(name,score['checks'],score['missing'])
        return name,{**spec,'reward':score['reward'],'diagnostic_total':score['total'],'checks':score['checks'],'scenario_status':score['scenario_status']}

    with ThreadPoolExecutor(max_workers=3) as pool:
        pending=pool.submit(run_oracle,oracle,dest,scope)
        scores=dict(pool.map(verify_one,fixtures.items()))
        save(dest/'controls/results.json',scores)
        pending.result()


def run_oracle(command,dest,scope):
    with (dest/'oracle.log').open('w') as log:
        subprocess.run(command,env=ENV,check=True,stdout=log,stderr=subprocess.STDOUT)
    receipts={}
    for p in (dest/'jobs/oracle-v4').glob('*/result.json'):
        r=j(p)
        reward=(r.get('verifier_result') or {}).get('rewards',{}).get('reward')
        assert reward==1 and not r.get('exception_info'), (p,r.get('exception_info'),reward)
        receipts[r['task_name']]={'reward':reward,'sha256':sha(p)}
    assert set(receipts)==set(scope), receipts
    save(dest/'oracle-receipts.json',receipts)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int,default=260511)
    parser.add_argument('--base',type=Path,default=ROOT/'release-v3/DCFEval')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--validate',action='store_true')
    args=parser.parse_args()
    source=args.base.resolve()
    dest=args.output.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('Use a new output directory.')
    stage(source,dest,args.seed)
    if args.validate:
        validate(source,dest)


if __name__=='__main__':
    main()
