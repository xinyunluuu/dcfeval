"""Repeat the failed GPT Q10 trial exactly once, using its previous configuration."""
import argparse
from copy import deepcopy
import getpass
import os

from harbor.models.task.task import Task
from run_suite import ENV, H, ROOT, cli, hashes, j, now, run, save, sha, validated_config

FRONTIER = ROOT/'release-v4.1/frontier'
OUT = FRONTIER/'q10-gpt-retry'
OLD = 'v41-gpt-q10-int25'
JOB = OLD+'-retry1'
TASK = 'q10-int25'
KEY = 'SHUBIAOBIAO_API_KEY'


def preflight():
    assert not (ROOT/'runs'/JOB).exists() and not (OUT/'attempt.json').exists()
    prior = j(FRONTIER/'preflight.json')
    orig = j(FRONTIER/'receipts'/f'{OLD}.json')
    assert not orig['valid'] and not orig['submitted'] and orig['error']=='InternalServerError'
    assert all(sha(ROOT/orig['path']/p)==h for p,h in orig['files'].items())
    config = j(ROOT/'runs'/OLD/'config.json')
    assert config==prior['jobs'][OLD]['config']
    command = list(prior['jobs'][OLD]['command'])
    command[command.index('--job-name')+1] = JOB
    resolved, _ = validated_config('gpt',command)
    assert config|{'job_name':JOB}==resolved and resolved['n_attempts']==1 and resolved['retry']['max_retries']==0
    files=prior['tasks'][TASK]
    task=FRONTIER/'tasks'/TASK
    assert hashes(task)==hashes(FRONTIER.parent/'DCFEval'/TASK)==files['hashes']
    assert Task(task).checksum==files['harbor_checksum']==orig['checksum']
    versions=cli([H.parent/'python','-c',"import importlib.metadata as m;print(m.version('harbor'),m.version('litellm'))"]).strip()
    assert versions==prior['versions']
    templates=H.parents[1]/'lib/python3.12/site-packages/harbor/agents/terminus_2'
    assert all(sha(templates/p)==h for p,h in prior['system_templates'].items())
    images={tag:h for tag,h in prior['images'].items() if '-q10-' in tag}
    assert len(images)==2 and all(cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==h for tag,h in images.items())
    fields = deepcopy(prior['field_by_field'])
    fields['instance_set']=[TASK]
    for field in ('evidence_rendering','user_prompt','rubric'):
        fields[field]={TASK:fields[field][TASK]}
    fields.update(models=[resolved['agents'][0]['model_name']],images=images,
                  randomization='One new independent draw, same parameters as previous trial.',
                  logging='New job, preserve first receipt and artifacts.',
                  resume_behavior='No resume or retry within this new trial; one attempt marker.')
    data={'utc':now(),'status':'passed','field_by_field':fields,'trial':JOB,'previous_trial':OLD,
          'intended_change':'One fresh trial after an invalid provider response. Job name only in resolved config diff.',
          'control_preflight':sha(FRONTIER/'preflight.json'),'control_receipt':sha(FRONTIER/'receipts'/f'{OLD}.json'),
          'task':files,'versions':versions,'system_templates':prior['system_templates'],
          'config':resolved,'config_diff':{'job_name':[OLD,JOB]},'command':command,'images':images}
    save(OUT/'preflight.json',data)
    return data


def execute():
    audit = preflight()
    key = os.environ.get(KEY) or getpass.getpass('GPT route key: ')
    assert key
    assert hashes(FRONTIER/'tasks'/TASK)==audit['task']['hashes']
    assert all(cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==h for tag,h in audit['images'].items())
    with (OUT/'attempt.json').open('x') as marker:
        marker.write('{"started_utc":"'+now()+'"}\n')
    print('Verified preflight. Starting one GPT Q10 retry.',flush=True)
    records = run(audit['command'],JOB,{**ENV,KEY:key},key)
    assert set(records)=={TASK}
    receipt=records[TASK]
    base=ROOT/receipt['path']
    assert receipt['checksum']==audit['task']['harbor_checksum']
    assert j(ROOT/'runs'/JOB/'config.json')==audit['config']
    desired=['result.json','lock.json','verifier/scorecard.json','agent/trajectory.json','artifacts/app/output.xlsx']
    files={p:sha(base/p) for p in desired if (base/p).is_file()}
    card=j(base/'verifier/scorecard.json') if 'verifier/scorecard.json' in files else {}
    save(OUT/'receipt.json',{'task':TASK,'model':'gpt',**receipt,'score':card.get('total'),'axes':card.get('axes'),
                             'submitted':'artifacts/app/output.xlsx' in files,'files':files})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    if parser.parse_args().run:
        execute()
    else:
        preflight()
        print('Preflight passed. No API requests.')
