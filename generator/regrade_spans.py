"""Freeze a single syntax-only correction, then regrade captured artifacts with Harbor (zero model calls)."""
from pathlib import Path
import json,subprocess,shutil,tomllib,sys
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from run_suite import ROOT,D,H,ENV,hashes,sha,save,j,trials
BASE=ROOT/'regrade-final';FRESH=BASE/'DCFEval';JOBS=BASE/'jobs'
CHANGE="""  # Canonicalize only redundant source notation; never override a conflicting source.
  src=src.strip()
  src=re.sub(r'\\.(?:txt|htm|html)$','',src,flags=re.I)
  if ':' in src:
   owner, qualifier=src.split(':',1)
   if owner.strip().upper() in {*d['docs'],'IC','PLAN','OPS','ENG'} and qualifier.strip().casefold()==ref.casefold():
    src=owner.strip()
  if src.upper() in d['docs']:
   # A bounded contiguous citation is valid if it contains exactly one known economic fact.
   span=re.fullmatch(r'L?(\\d+)\\s*[-–—:]\\s*L?(\\d+)',ref,re.I)
   if span:
    lo,hi=map(int,span.groups())
    if lo<=hi<lo+24:
     hits=[x for x in d['facts'].values() if x['doc']==src.upper() and any(lo<=i<=hi for i in [x['line'],*x['equiv']])]
     if len(hits)==1:ref='L'+str(hits[0]['line'])
"""
def stage(t):
 nt=FRESH/t.name;shutil.copytree(t,nt,dirs_exist_ok=True)
 if not (nt/'tests/truth.json').exists():return None
 g=nt/'tests/grade.py';text=g.read_text();match="  if '!' not in addr:continue"
 assert text.count(match)==1;g.write_text(text.replace(match,CHANGE+match))
 tag='dcf-harbor-verifier:span-'+t.name
 cfg=nt/'task.toml';cfg.write_text(cfg.read_text().replace('dcf-harbor-verifier:'+t.name,tag))
 with (BASE/(t.name+'-build.log')).open('w') as f:
  subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,nt/'tests'],stdout=f,stderr=subprocess.STDOUT,check=True,env=ENV)
 old=hashes(t);new=hashes(nt);assert set(old)==set(new) and {k for k in old if old[k]!=new[k]}=={'tests/grade.py','task.toml'}
 return [sha(t/'tests/grade.py'),sha(g),subprocess.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],text=True).strip()]
def setup():
 BASE.mkdir(exist_ok=True);JOBS.mkdir(exist_ok=True);published=BASE/'preflight.json'
 if published.exists():
  o=j(published);assert o['hashes']=={t.name:hashes(t) for t in FRESH.iterdir()};return
 tasks=sorted(D.iterdir())
 with ThreadPoolExecutor(max_workers=2) as pool:images=dict(zip([t.name for t in tasks],pool.map(stage,tasks)))
 conf=j(ROOT/'audits/paid.json')['field_by_field'];conf.update(models=[],temperature=None,token_limits=0,tool_exposure='Harbor jobs regrade, separate offline verifier only; same captured workbook, no agent',workflow_and_memory='new independent recalc of same saved file',system_prompt=None,logging='save both initial and revised receipts',resume_behavior='one regrade per original artifact',instance_set='all original Oracle artifacts and both model arms; 05/12 unchanged')
 save(published,dict(status='passed',utc=datetime.now(timezone.utc).isoformat(),field_by_field=conf,independent_variable='evidence syntax only: identical qualifier, file extension or short contiguous span (1–24 lines) covering exactly one registered fact in that document. Conflicts, wrong periods, broad or ambiguous spans do not bind. No matching by amount; original numerical and formula checks unchanged.',images=images,hashes={t.name:hashes(t) for t in tasks for t in [FRESH/t.name]},script=sha(Path(__file__))))
def run(job):
 setup();target=JOBS/job
 old=ROOT/'runs'/job;args=[str(H),'jobs','regrade',str(old),'-p',str(FRESH),'-e','docker','-n','1','-o',str(JOBS),'--job-name',job]
 cfg=j(BASE/'preflight.json')
 items={p.parent.name:dict(sha256=sha(p.parent/'artifacts/app/output.xlsx') if (p.parent/'artifacts/app/output.xlsx').exists() else None,
  scorecard=sha(p.parent/'verifier/scorecard.json') if (p.parent/'verifier/scorecard.json').exists() else None) for p in old.glob('*/result.json')}
 assert items
 if target.exists():
  assert len(list(target.glob('*/result.json')))==len(items);return
 save(BASE/(job+'-preflight.json'),dict(parent=sha(BASE/'preflight.json'),original_job_config=sha(old/'config.json'),source_artifacts=items,command=args,model_calls=0))
 with (BASE/(job+'.log')).open('w') as log:subprocess.run(args,env=ENV,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
 r=[j(p) for p in target.glob('*/result.json')]
 assert len(r)==len(items) and all(d.get('verifier_result') is not None for d in r),job
if __name__=='__main__':
 if sys.argv[1]=='setup':setup()
 else:run(sys.argv[1])
