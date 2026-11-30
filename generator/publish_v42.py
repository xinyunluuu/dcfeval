"""Publish the verified Q04/Q10 contract changes and replay the four original workbooks."""
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import tomllib

from operating_formats import install_contract
from run_suite import ENV, ROOT, cli, hashes, j, now, save, sha
from verifier_release import install_verifier

PREVIOUS=ROOT/'release-v4.1'
RELEASE=ROOT/'release-v4.2'
FOCUS={'q04-ms24','q10-int25'}


def stage():
    prior=j(PREVIOUS/'manifest.json')
    before=prior['hashes']
    source=PREVIOUS/'DCFEval'
    assert {t.name:hashes(t) for t in source.iterdir()}==before
    tasks=RELEASE/'DCFEval'
    shutil.copytree(source,tasks)
    images={}
    for name in sorted(FOCUS):
        task=tasks/name
        spec=j(task/'tests/truth.json')
        old=spec.copy()
        install_contract(task,spec)
        assert all(spec[k]==v for k,v in old.items() if k!='manual_review')
        save(task/'tests/truth.json',spec)
        images.update(install_verifier(task))
        if name=='q10-int25':
            config=task/'task.toml'
            text=config.read_text()
            original=tomllib.loads(text)['environment']['docker_image']
            fingerprint=sha256(json.dumps(hashes(task/'environment'),sort_keys=True).encode()).hexdigest()[:12]
            tag=f'dcf-harbor-agent:q10-v42-{fingerprint}'
            subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,str(task/'environment')],
                           env=ENV,check=True,capture_output=True)
            config.write_text(text.replace(original,tag))
            images[tag]=cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()
    after={t.name:hashes(t) for t in tasks.iterdir()}
    changed={n:sorted(k for k in before[n].keys()|after[n].keys() if before[n].get(k)!=after[n].get(k)) for n in before}
    core={'task.toml','tests/truth.json','tests/grade.py','tests/operating_formats.py'}
    assert {n for n,files in changed.items() if files}==FOCUS
    assert set(changed['q04-ms24'])==core
    assert set(changed['q10-int25'])==core|{'environment/materials/投委会预算.csv','environment/materials/审批摘录.md'}
    for n in FOCUS:
        old_config=tomllib.loads((source/n/'task.toml').read_text())
        new_config=tomllib.loads((tasks/n/'task.toml').read_text())
        for role in ('environment','verifier'):
            v0,v1=(old_config[role],new_config[role])
            if role=='verifier':
                v0,v1=(v0['environment'],v1['environment'])
            v0['docker_image']=v1['docker_image']
        assert old_config==new_config
    save(RELEASE/'manifest.json',{'base_manifest':sha(PREVIOUS/'manifest.json'),'hashes':after,'changed':changed,'images':images})


def validate():
    manifest=j(RELEASE/'manifest.json')
    old=j(PREVIOUS/'manifest.json')
    tasks=RELEASE/'DCFEval'
    assert {t.name:hashes(t) for t in tasks.iterdir()}==manifest['hashes']
    plan={}
    expected_archive={'q04-ds':(100,1),'q04-gpt':(43,0),'q10-ds':(62,0),'q10-gpt':(55,0)}
    frontier=PREVIOUS/'frontier'
    chosen={
        'q04-ds':frontier/'receipts/v41-ds-q04-ms24.json',
        'q04-gpt':frontier/'receipts/v41-gpt-q04-ms24.json',
        'q10-ds':frontier/'receipts/v41-ds-q10-int25.json',
        'q10-gpt':frontier/'q10-gpt-retry/receipt.json',
    }

    def add(n, name, book, reward, kind, scored=None):
        conf=tomllib.loads((tasks/n/'task.toml').read_text())
        tag=conf['verifier']['environment']['docker_image']
        image=manifest['images'][tag]
        assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==image
        folder=RELEASE/'replay'/name
        args=['docker','run','--rm','--network','none','--pull','never','--cpus','2','--memory','4096m',
              '-v',f'{book}:/app/output.xlsx:ro','-v',f'{folder}:/logs/verifier',
              '--entrypoint','/bin/bash',image,'/tests/test.sh']
        plan[name]={'task':n,'expected':reward,'kind':kind,'expected_score':scored,
                    'workbook':str(book.relative_to(ROOT)),'sha256':sha(book),'command':args,
                    'receipt':f'replay/{name}/scorecard.json','image':image}

    for name, receipt in chosen.items():
        record=j(receipt)
        base=ROOT/record['path']
        assert record['valid'] and record['submitted']
        assert all(sha(base/path)==digest for path,digest in record['files'].items())
        book=base/'artifacts/app/output.xlsx'
        score,reward=expected_archive[name]
        add(record['task'],name,book,reward,'archive',score)
        plan[name].update(model=record['model'],original_score=record['score'],original_reward=record['reward'],
                          original_receipt=receipt.relative_to(ROOT).as_posix(),
                          original_receipt_sha256=sha(receipt),original_scorecard=(base/'verifier/scorecard.json').relative_to(ROOT).as_posix())
    for n in sorted(FOCUS):
        add(n,'reference-'+n,tasks/n/'solution/reference.xlsx',1,'reference',100)
    controls_base=ROOT/'release-v4-final/controls'
    for name,record in j(controls_base/'results.json').items():
        task=next(n for n in FOCUS if name.startswith(n+'-'))
        book=controls_base/'workbooks'/f'{name}.xlsx'
        assert sha(book)==record['workbook_sha256']
        add(task,name,book,record['expected'],'control')
    assert len(plan)==17
    scope={n:manifest['hashes'][n] for n in sorted(FOCUS)}
    fields={'models':[],'instance_set':list(plan),'evidence_rendering':{n:{k:v for k,v in vals.items() if k.startswith('environment/materials/')} for n,vals in scope.items()},
            'system_prompt':None,'user_prompt':{n:f['instruction.md'] for n,f in scope.items()},
            'tool_exposure':'same local LibreOffice base, frozen inputs read-only, network disabled',
            'skill_index':[],'trigger_visibility':[],'skill_autonomy_and_limits':None,
            'workflow_and_memory':'fixed workbooks, no session state, recalculated per verifier',
            'temperature':None,'token_limits':0,'judge_model':None,
            'rubric':{n:{k:v for k,v in vals.items() if k.startswith('tests/')} for n,vals in scope.items()},
            'penalty_scale':'same five axes and reward gate','randomization':'none',
            'logging':'full scorecards and input hashes','resume_behavior':'read-only archived model workbooks, no API or resubmission'}
    save(RELEASE/'preflight.json',{'utc':now(),'model_api_calls':0,'control_manifest':sha(PREVIOUS/'manifest.json'),
          'manifest':sha(RELEASE/'manifest.json'),'intended_change':manifest['changed'],'field_by_field':fields,'jobs':plan,
          'archived_reviews_use_original_materials':{key:old['hashes'][row['task']]['instruction.md']
            for key,row in plan.items() if row['kind']=='archive'}})

    def grade(item):
        name,trial=item
        spot=RELEASE/trial['receipt']
        spot.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(trial['command'],env=ENV,check=True,timeout=420)
        card=j(spot)
        assert sha(ROOT/trial['workbook'])==trial['sha256']
        assert card['reward']==trial['expected'] and (trial['expected_score'] is None or card['total']==trial['expected_score']),(
            name,card['total'],card['reward'],card.get('cash_layout'),card['missing'],card['checks'])
        print(name,card['total'],card['reward'],flush=True)
        return name,{k:v for k,v in trial.items() if k!='command'}|{
            'score':card['total'],'reward':card['reward'],'axes':card['axes'],'cash_layout':card.get('cash_layout'),
            'receipt_sha256':sha(spot)}
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=dict(pool.map(grade,plan.items()))
    save(RELEASE/'results.json',results)


if __name__=='__main__':
    stage()
    validate()
