import hashlib,json,os,sys,subprocess,shutil,tempfile,zipfile
from pathlib import Path
from datetime import datetime,timezone
from openpyxl import load_workbook
from generate import ROOT,SOURCE,SOURCE_HASH,h,save,produce,make,screen,facts
RULE=ROOT/'rules'
IMAGE='sha256:1b7424ca9fae4255b4a6ce3e1372cdc8e511deb90dc4378ac6ec77de2b02176c'
DEP=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
def stamp():return datetime.now(timezone.utc).isoformat()
def files():return {p.name:h(p) for p in sorted(RULE.iterdir()) if p.is_file()}
def load(p):return json.loads(p.read_text())
def fixed(p,obj):
 if p.exists():
  previous=load(p)
  if previous!=obj:raise ValueError('Frozen fields differ: '+p.name)
 else:save(p,obj)
def freeze():
 assert h(SOURCE)==SOURCE_HASH
 assert subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',IMAGE],text=True).strip()==IMAGE
 original=ROOT/'freeze.json'
 digest=hashlib.sha256(json.dumps(files(),sort_keys=True).encode()).hexdigest()
 payload=dict(files=files(),source_sha256=SOURCE_HASH,rules_digest=digest,
    seed_protocol='first 32 bits of SHA256(disney05/blind/v1 + rules_digest), scan ascending. First release + first no_capacity_conflict. No discovery seed exported.',
    selection='one held-out published packet, one unpublished rejection',
    field_audit=common(),expected_axes={'low':[20,15,35,15,15],'high':[20,15,35,15,15],'over':[20,10,35,0,9]})
 fixed(original,dict(utc=load(original)['utc'] if original.exists() else stamp(),**payload))
 return digest
def common():
 return dict(models=[],instance_set='Disney 05; same single accepted seed in all arms',evidence_rendering='same K24 full HTML and three operating CSVs, IC.csv; identical byte hashes checked at audit',
 system_prompt=None,user_prompt=h(RULE/'task.md'),tool_exposure=IMAGE+' headless LibreOffice; docker --network none; no agent',
 skill_index=[],trigger_visibility=[],skill_autonomy_limits=None,workflow_and_memory='fresh workbook copy for each intervention; no agent session or memory',
 temperature=None,token_limits=0,judge_model=None,rubric=h(RULE/'contract.md'),penalty_scale=[20,15,35,15,15],
 randomization='precommitted blind seed selection, deterministic probes',logging='raw nine scenarios, complete outputs, score items, seed trace, cell diff',
 resume='immutable rule hashes checked, rebuild and recalc from raw; no cached score reuse')
def cells(p):
 b=load_workbook(p)
 return {(s.title,c.coordinate):c.value for s in b for row in s for c in row if c.value is not None}
def main():
 digest=freeze()
 start=int.from_bytes(hashlib.sha256(('disney05/blind/v1'+digest).encode()).digest()[:4],'big')
 produce(start)
 d=load(ROOT/'instance.json');rej=load(ROOT/'discard.json')['instance']
 for obj in (d,rej):assert make(obj['seed'],facts())==obj
 out=ROOT/'work';out.mkdir(exist_ok=True);reports=ROOT/'reports';reports.mkdir(exist_ok=True)
 modes=['low','high','over']
 with tempfile.TemporaryDirectory() as temp:
  tmp=Path(temp);(tmp/'node_modules').symlink_to(DEP/'node/node_modules',target_is_directory=True);shutil.copyfile(RULE/'book.mjs',tmp/'book.mjs')
  for n in modes:
   subprocess.run([DEP/'node/bin/node',tmp/'book.mjs',ROOT/'instance.json',out/(n+'.xlsx'),n],check=True)
 base=cells(out/'low.xlsx');diff={}
 for n in ('high','over'):
  cur=cells(out/(n+'.xlsx'));delta=[dict(sheet=k[0],cell=k[1],before=base.get(k),after=cur.get(k)) for k in base.keys()|cur.keys() if base.get(k)!=cur.get(k)]
  assert len(delta)==1,(n,delta)
  assert (delta[0]['sheet'],delta[0]['cell'])==({'high':('Inputs','B23'),'over':('Hotel','H12')}[n]),delta
  diff[n]=delta
 sha={p.name:h(p) for p in (ROOT/'agent').iterdir() if p.is_file()}
 assert sha['instruction.md']==common()['user_prompt'] and sha['K24.htm']==SOURCE_HASH
 sets={n:{**common(),'seed':d['seed'],'material_hashes':sha,'verifier_hash':h(RULE/'grade.py')} for n in modes}
 assert all(sets[n]==sets['low'] for n in modes) and files()==load(ROOT/'freeze.json')['files']
 save(ROOT/'preflight.json',dict(utc=stamp(),status='passed',config=sets,configuration_diffs={'high':{},'over':{}},
     intervention_vs_low=diff,input_artifacts={n:h(out/(n+'.xlsx')) for n in modes},case=d['seed'],frozen=h(ROOT/'freeze.json'),model_calls=0))
 for n in modes:
  subprocess.run(['docker','run','--pull','never','--rm','--network','none','--entrypoint','/usr/bin/python3','-v',str(ROOT)+':/pilot:ro','-v',str(reports)+':/observed',IMAGE,'/pilot/rules/grade.py','/pilot/work/'+n+'.xlsx','/pilot/instance.json','/observed/'+n+'.json'],check=True)
 data={n:load(reports/(n+'.json')) for n in modes}
 for n in modes:
  r=data[n];print(n,r['axes'],r['total'],r['passed'],flush=True)
  assert list(r['axes'].values())==load(ROOT/'freeze.json')['expected_axes'][n],r['checks']
  assert r['passed']==(n!='over')
  cached=load_workbook(reports/(n+'.xlsx'),data_only=True)
  assert all(abs(cached['Out'][k].value-v)<1e-5 for k,v in r['observed']['base'].items())
 assert data['low']['observed']['base']['B9']!=data['high']['observed']['base']['B9']
 save(ROOT/'results.json',{n:{k:r[k] for k in ('axes','total','passed','rate','band','gates')} for n,r in data.items()})
 with zipfile.ZipFile(ROOT/'Disney05-Agent.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
  for p in sorted((ROOT/'agent').iterdir()):z.write(p,p.name)
if __name__=='__main__':main()
