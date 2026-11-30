"""Require a complete set, render summary and verify the deliverable archive."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,io,json,zipfile,re,sys,hashlib
from summary import rows,ROOT,main as export
from diagnose import main as diagnostics
from report import report
from baseline import observations
from package import INTEGRATED_RELEASE, OPERATING_RELEASE, REVIEW_RELEASE, run as package, published_release
from ability_report import main as ability_report
from research_diagnostics import main as research_diagnostics
from observed_findings import update as update_findings
from task_names import TASK_NAMES
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def finish():
 r=rows()
 assert {(x['n'],x['model']) for x in r}=={(i,m) for i in range(1,13) for m in ('ds','gpt')}
 assert all(x['reward'] in (0,1) and x['axes'] is not None and len(x['axes'])==5 for x in r)
 for x in r:
  assert abs(sum(x['axes'])-x['score'])<1e-8
  if x['n'] not in (5,12) and x['submitted']:assert x['regraded_path']
 raw=json.loads((ROOT/'audits/oracle-receipts.json').read_text())
 assert len(raw)==12 and all(x['reward']==1 and not x['error'] for x in raw.values())
 oracle=[json.loads(p.read_text()) for p in (ROOT/'regrade-final/jobs/oracle-all12').glob('*/result.json')]
 assert len(oracle)==12 and all(x['verifier_result']['rewards']['reward']==1 and not x['exception_info'] for x in oracle)
 export();diagnostics();save(ROOT/'base-nine.json',observations());ability_report();research_diagnostics();update_findings();report()
 zpath=ROOT/'DCF12-笔试交付.zip'
 with TemporaryDirectory(dir=ROOT) as temporary:
  staged=Path(temporary)/zpath.name
  package(staged)
  verify_archive(staged)
  if published_release() in (INTEGRATED_RELEASE, REVIEW_RELEASE):
   stage_task_archive(ROOT/'DCFEval任务集.zip',staged)
  staged.replace(zpath)
 print('Verified 12 Oracle, 24 score vectors, archive integrity and credential scan.')

def verify_archive(path):
 version=published_release()
 with zipfile.ZipFile(path) as z:
  manifest=json.loads(z.read(f'{version}/manifest.json'))
  hashes=manifest.get('task_hashes', manifest.get('hashes'))
  oracle_version=INTEGRATED_RELEASE if version==REVIEW_RELEASE else version
  receipts=json.loads(z.read(f'{oracle_version}/oracle-receipts.json'))
  assert set(receipts)==set(hashes) and all(x['reward']==1.0 for x in receipts.values())
  assert '设计附录/Q04参数推导.md' in z.namelist()
  for name, entries in json.loads((ROOT/'regrade-final/preflight.json').read_text())['hashes'].items():
   for path, digest in entries.items():
    assert hashlib.sha256(z.read(f'regrade-final/DCFEval/{name}/{path}')).hexdigest()==digest
  published={n.split('/')[1] for n in z.namelist() if n.startswith('DCFEval/') and n.endswith('/task.toml')}
  assert len(published)==12 and published=={TASK_NAMES.get(t,t) for t in hashes}
  for task, entries in hashes.items():
   for path, digest in entries.items():
    assert hashlib.sha256(z.read(f'DCFEval/{TASK_NAMES.get(task,task)}/{path}')).hexdigest()==digest
  if version==REVIEW_RELEASE:
   previous=json.loads(z.read(f'{INTEGRATED_RELEASE}/manifest.json'))
   verify_integrated(z,previous,receipts)
   verify_review(z,manifest,previous)
  elif version==INTEGRATED_RELEASE:
   assert f'{version}/版本说明.md' in z.namelist()
   assert hashes==verify_integrated(z,manifest,receipts)
  elif version != 'release-v3':
   assert f'{version}/版本说明.md' in z.namelist()
   baseline=json.loads(z.read('release-v3/manifest.json'))['hashes']
   assert {t for t in hashes if hashes[t]!=baseline[t]}=={'q04-ms24','q10-int25'}
   for name, outcome in json.loads(z.read(f'{version}/controls/results.json')).items():
    assert outcome['reward']==outcome['expected']
    assert hashlib.sha256(z.read(f'{version}/controls/workbooks/{name}.xlsx')).hexdigest()==outcome['workbook_sha256']
   for task, receipt in receipts.items():
    record, = [n for n in z.namelist() if n.startswith(f'{version}/jobs/oracle-v4/{task}__') and n.endswith('/result.json')]
    assert hashlib.sha256(z.read(record)).hexdigest()==receipt['sha256']
  assert json.loads(z.read('controls/final/results.json'))==json.loads(z.read('controls/results.json'))
  revision='证据更新实验/'
  roots={k for k in z.namelist() if k.startswith(revision+'RevisionEval/') and k.endswith('/task.toml')}
  assert len(roots)==6
  for name,expected in [('oracle-results.json',1),('negative-results.json',0)]:
   verified=json.loads(z.read(revision+name))
   assert len(verified)==6 and all(row['reward']==expected for row in verified.values())
  assert z.read('README.md').count('已落地的证据更新补充集'.encode())==1
  if (ROOT/'冻结实测/preflight.json').is_file():
   frozen=json.loads(z.read('冻结实测/preflight.json'))
   current=json.loads(z.read('冻结实测/results.json'))
   assert len(current)==len(frozen['jobs'])==24 and {r['job'] for r in current}==set(frozen['jobs'])
   for task,paths in frozen['task_files'].items():
    for rel,digest in paths.items():
     assert hashlib.sha256(z.read('冻结实测/tasks/'+task+'/'+rel)).hexdigest()==digest
   for row in current:
    assert row['files'].get('result.json')
    for rel,digest in row['files'].items():
     assert hashlib.sha256(z.read(row['receipt']+'/'+rel)).hexdigest()==digest
  keypat=re.compile(rb'(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{25,}')
  for file in z.namelist():
   if file.endswith(('.json','.py','.txt','.md','.csv')) and keypat.search(z.read(file)):raise ValueError('Possible credential in package: '+file)
def verify_integrated(archive,manifest,receipts):
 version=INTEGRATED_RELEASE
 hash_bytes=lambda p:hashlib.sha256(archive.read(p)).hexdigest()
 assert manifest['base_manifest']==hash_bytes(f'{OPERATING_RELEASE}/manifest.json')
 baseline=json.loads(archive.read(f'{OPERATING_RELEASE}/manifest.json'))['task_hashes']
 current=manifest['hashes']
 scorer=hash_bytes('release-v3.1/DCFEval/q04-ms24/tests/grade.py')
 for task,files in current.items():
  assert set(files)==set(baseline[task])
  changed={rel for rel,digest in files.items() if digest!=baseline[task][rel]}
  assert changed==set(manifest['changed'][task])
  assert changed<={'task.toml','tests/grade.py','tests/truth.json','tests/pilot.py'}
  if 'tests/truth.json' in files:
   assert files['tests/grade.py']==scorer
  if task.startswith('q05'):
   assert files['tests/pilot.py']==hash_bytes('generator/reviewed_pilot.py')
  assert hash_bytes(f'{version}/'+receipts[task]['path'])==receipts[task]['sha256']
 before=json.loads(archive.read(f'{version}/preflight.json'))
 assert before['model_api_calls']==0 and before['task_manifest']==hash_bytes(f'{version}/manifest.json')
 controls=json.loads(archive.read(f'{version}/controls/results.json'))
 assert len(controls)==30 and set(controls)==set(before['controls'])
 for key,v in controls.items():
  assert v['reward']==v['expected']==before['controls'][key]['expected']
  original_path=Path(before['controls'][key]['workbook'])
  assert v['workbook_sha256']==before['controls'][key]['workbook_sha256']
  assert hash_bytes(original_path.relative_to(ROOT).as_posix())==v['workbook_sha256']
  assert hash_bytes(f"{version}/{v['receipt']}")==v['sha256']
 notes=json.loads(archive.read(f'{version}/待裁决口径.json'))
 assert set(notes)=={'q09-int25','q10-int25'}
 regression=json.loads(archive.read('release-v3.1/results.json'))
 original=json.loads(archive.read('冻结实测/主集逐卷复核/frozen-replay.json'))
 assert len(original)==24 and {k for k,v in regression.items() if v['kind']=='archive'}==set(original)
 assert regression['Q09-gpt']['reward']==1 and original['Q09-gpt']['reward']==0
 assert regression['Q10-gpt']['score']==61
 assert 'release-v3.1/原卷回归.csv' in archive.namelist()
 replay=json.loads(archive.read(f'{version}/archived-replay/results.json'))
 replay_audit=json.loads(archive.read(f'{version}/archived-replay/preflight.json'))
 assert replay_audit['model_api_calls']==0 and replay_audit['published_manifest']==hash_bytes(f'{version}/manifest.json')
 assert set(replay)==set(original)==set(replay_audit['jobs'])
 for label,row in replay.items():
  trial=replay_audit['jobs'][label]
  assert (row['score'],row['reward'])==(regression[label]['score'],regression[label]['reward'])
  assert trial['book_sha256']==row['book_sha256']
  assert row['contract']==('release-v3.1' if label[:3] in {'Q04','Q10'} else version)
  assert hash_bytes(f"{version}/{row['receipt']}")==row['sha256']
 regenerated=json.loads(archive.read(f'{version}/regeneration-check.json'))
 assert set(regenerated['verified_task_verifier_hashes'])==set(current)
 for task, graders in regenerated['verified_task_verifier_hashes'].items():
  for rel,digest in graders.items():
   assert current[task][rel]==digest==regenerated['task_hashes'][task][rel]
 assert set(regenerated['reference_replays'])=={'q04-ms24','q10-int25'}
 for task,row in regenerated['reference_replays'].items():
  assert row['reward']==1 and row['score']==100
  assert hash_bytes(f"{version}/{row['receipt']}")==row['sha256']
 if f'{version}/frontier/实测结果.md' in archive.namelist():
  verify_frontier(archive,version,current,hash_bytes)
 return current

def verify_review(archive,manifest,prior):
 prefix=REVIEW_RELEASE
 digest=lambda name:hashlib.sha256(archive.read(name)).hexdigest()
 assert manifest['base_manifest']==digest(f'{INTEGRATED_RELEASE}/manifest.json')
 for task, before in prior['hashes'].items():
  after=manifest['hashes'][task]
  diff={f for f in before.keys()|after.keys() if before.get(f)!=after.get(f)}
  assert diff==set(manifest['changed'][task])
 assert {n for n,diff in manifest['changed'].items() if diff}=={'q04-ms24','q10-int25'}
 for task in ('q04-ms24','q10-int25'):
  entries=manifest['hashes'][task]
  assert entries['tests/grade.py']==digest('generator/reviewed_grader.py')
  assert entries['tests/operating_formats.py']==digest('generator/operating_formats.py')
 audit=json.loads(archive.read(f'{prefix}/preflight.json'))
 assert audit['model_api_calls']==0 and audit['manifest']==digest(f'{prefix}/manifest.json')
 results=json.loads(archive.read(f'{prefix}/results.json'))
 assert len(results)==17 and set(results)==set(audit['jobs'])
 for label,result in results.items():
  assert digest(result['workbook'])==result['sha256']
  assert digest(f"{prefix}/{result['receipt']}")==result['receipt_sha256']
  assert result['reward']==result['expected']
  if result['kind']=='archive':
   assert digest(result['original_receipt'])==result['original_receipt_sha256']
   old=json.loads(archive.read(result['original_receipt']))
   assert (old['score'],old['reward'])==(result['original_score'],result['original_reward'])
 assert {n:v['score'] for n,v in results.items() if v['kind']=='archive'}=={'q04-ds':100,'q04-gpt':43,'q10-ds':62,'q10-gpt':55}
 assert f'{prefix}/复评报告.md' in archive.namelist() and f'{prefix}/正式与复核成绩.csv' in archive.namelist()
 total=f'{prefix}/12题成绩总表'
 if total+'.csv' in archive.namelist():
  merged=list(csv.DictReader(io.StringIO(archive.read(total+'.csv').decode('utf-8-sig'))))
  assert len(merged)==24 and len({(row['题目'],row['模型']) for row in merged})==24
  for row in merged:
   for kind in ('正式','复核'):
    card=json.loads(archive.read(row[kind+'回执'].removeprefix('../')))
    assert float(row[kind+'分'])==card.get('total',card.get('score'))
    assert float(row[kind+'reward'])==card.get('reward',int(card.get('passed',False)))
  assert total+'.md' in archive.namelist()

def verify_frontier(archive,version,current,hash_bytes):
 prefix=f'{version}/frontier'
 plan=json.loads(archive.read(f'{prefix}/preflight.json'))
 assert plan['status']=='passed' and plan['manifest']==hash_bytes(f'{version}/manifest.json')
 assert set(plan['tasks'])=={'q04-ms24','q10-int25'} and len(plan['jobs'])==4
 assert {(v['role'],v['task']) for v in plan['jobs'].values()}=={(m,t) for m in ('ds','gpt') for t in plan['tasks']}
 assert f'{prefix}/逐题成绩.csv' in archive.namelist()
 for task, record in plan['tasks'].items():
  assert record['hashes']==current[task]
  for rel,digest in record['hashes'].items():
   assert hash_bytes(f'{prefix}/tasks/{task}/{rel}')==digest
 for job,trial in plan['jobs'].items():
  assert archive.read(f'{prefix}/attempts/{job}.json')
  receipt=json.loads(archive.read(f'{prefix}/receipts/{job}.json'))
  assert (receipt['model'],receipt['task'])==(trial['role'],trial['task'])
  assert receipt['checksum']==plan['tasks'][receipt['task']]['harbor_checksum']
  assert json.loads(archive.read(f'runs/{job}/config.json'))==trial['config']
  for rel,digest in receipt['files'].items():
   assert hash_bytes(receipt['path']+'/'+rel)==digest
  raw=json.loads(archive.read(receipt['path']+'/result.json'))
  assert ((raw.get('verifier_result') or {}).get('rewards',{}).get('reward'))==receipt['reward']
  if 'verifier/scorecard.json' in receipt['files']:
   card=json.loads(archive.read(receipt['path']+'/verifier/scorecard.json'))
   assert card['total']==receipt['score'] and card['reward']==receipt['reward']
 retry_prefix=f'{prefix}/q10-gpt-retry'
 if f'{retry_prefix}/receipt.json' in archive.namelist():
  first='v41-gpt-q10-int25'
  old_file=f'{prefix}/receipts/{first}.json'
  old=json.loads(archive.read(old_file))
  audit=json.loads(archive.read(f'{retry_prefix}/preflight.json'))
  retry=json.loads(archive.read(f'{retry_prefix}/receipt.json'))
  job=audit['trial']
  assert not old['valid'] and not old['submitted']
  assert audit['control_receipt']==hash_bytes(old_file)
  assert audit['control_preflight']==hash_bytes(f'{prefix}/preflight.json')
  assert audit['task']==plan['tasks']['q10-int25'] and old['checksum']==retry['checksum']==audit['task']['harbor_checksum']
  assert audit['config']==dict(plan['jobs'][first]['config'],job_name=job)
  assert json.loads(archive.read(f'runs/{job}/config.json'))==audit['config']
  assert archive.read(f'{retry_prefix}/attempt.json')
  assert retry['task']=='q10-int25' and retry['model']=='gpt' and retry['path'].startswith(f'runs/{job}/')
  for rel,digest in retry['files'].items():
   assert hash_bytes(retry['path']+'/'+rel)==digest
  if retry['valid']:
   card=json.loads(archive.read(retry['path']+'/verifier/scorecard.json'))
   assert card['total']==retry['score'] and card['reward']==retry['reward']

def stage_task_archive(path,complete):
 staged=Path(complete).parent/path.name
 with zipfile.ZipFile(complete) as source, zipfile.ZipFile(staged,'w',zipfile.ZIP_DEFLATED) as subset:
  for name in source.namelist():
   if name.startswith('DCFEval/'):
    subset.writestr(name,source.read(name))
 with zipfile.ZipFile(staged) as subset:
  assert subset.testzip() is None
  manifest=json.loads((ROOT/published_release()/'manifest.json').read_text())['hashes']
  assert {p for p in subset.namelist()}=={f'DCFEval/{TASK_NAMES.get(t,t)}/{p}' for t,parts in manifest.items() for p in parts}
  for name,files in manifest.items():
   for file,digest in files.items():
    assert hashlib.sha256(subset.read(f'DCFEval/{TASK_NAMES.get(name,name)}/{file}')).hexdigest()==digest
 staged.replace(path)

if __name__=='__main__':finish()
