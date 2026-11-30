"""Build a portable submission archive from verified task artifacts and redacted run records."""
from pathlib import Path
import argparse,json,zipfile
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
EVAL=ROOT/'evaluation'
REPORTS=ROOT/'reports'
PILOT=ROOT.parent/'disney05-pilot';OLD=ROOT.parent/'intel-altera-dcf-v2/harbor'
dest=ROOT/'DCF12-笔试交付.zip'
OPERATING_RELEASE='release-v4-final'
INTEGRATED_RELEASE='release-v4.1'
REVIEW_RELEASE='release-v4.2'
def files(root):return [p for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts and not p.name.startswith('.')]
def add(z,p,target):z.write(p,str(target))
def published_release():
 review=EVAL/REVIEW_RELEASE
 if (review/'results.json').is_file() and (review/'版本说明.md').is_file():
  return REVIEW_RELEASE
 integrated=EVAL/INTEGRATED_RELEASE
 if (integrated/'oracle-receipts.json').is_file() and (integrated/'controls/results.json').is_file():
  return INTEGRATED_RELEASE
 return OPERATING_RELEASE if (EVAL/OPERATING_RELEASE).is_dir() else 'release-v3'
def run(output=dest):
 if not (EVAL/'comparison.json').exists():raise SystemExit('No evaluation report')
 published=published_release()
 if published in (OPERATING_RELEASE,INTEGRATED_RELEASE):
  receipts=json.loads((EVAL/published/'oracle-receipts.json').read_text())
  controls=json.loads((EVAL/published/'controls/results.json').read_text())
  assert len(receipts)==12 and all(r['reward']==1 for r in receipts.values())
  assert len(controls)==(30 if published==INTEGRATED_RELEASE else 11)
  assert all(r['reward']==r['expected'] for r in controls.values())
 if published==INTEGRATED_RELEASE:
  release=EVAL/published
  archived=json.loads((release/'archived-replay/results.json').read_text())
  assert len(archived)==24 and sum(r['contract']==published for r in archived.values())==20
  assert (release/'regeneration-check.json').is_file()
  assert (EVAL/published/'版本说明.md').is_file()
 with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for p in files(EVAL/'证据更新实验'):
   rel=p.relative_to(EVAL/'证据更新实验')
   if rel.parts[0]!='jobs' and p.suffix!='.log' or rel.parts[0]=='jobs' and p.name in ('result.json','scorecard.json','reward.txt','config.json'):
    add(z,p,Path('evaluation/证据更新实验')/rel)
  for p in files(ROOT/'DCFEval'):
   if p.suffix!='.log': add(z,p,Path('DCFEval')/p.relative_to(ROOT/'DCFEval'))
  for p in files(ROOT/'generator'):
   if p.suffix!='.log': add(z,p,Path('generator')/p.relative_to(ROOT/'generator'))
  for p in files(DATA):
   if p.suffix!='.log': add(z,p,Path('data')/p.relative_to(DATA))
  merged=(ROOT/'README.md').read_text()
  z.writestr('README.md',merged)
  for p in files(REPORTS):
   add(z,p,Path('reports')/p.relative_to(REPORTS))
  for name in ['Oracle成绩.json','base-nine.json','comparison.json','failure-evidence.json','generation.json']:
   p=EVAL/name
   if p.exists(): add(z,p,Path('evaluation')/name)
  for folder in ['audits','误判复核','能力复盘','冻结实测']:
   for p in files(EVAL/folder):
    if p.suffix!='.log': add(z,p,Path('evaluation')/folder/p.relative_to(EVAL/folder))
  for p in files(EVAL/'regrade-final'):
   rel=p.relative_to(EVAL/'regrade-final')
   if (len(rel.parts)==1 and p.suffix=='.json') or rel.parts[0]=='DCFEval' or (rel.parts[0]=='jobs' and p.name in ('result.json','scorecard.json','reward.txt','config.json')):
    add(z,p,Path('evaluation/regrade-final')/rel)
  history=('release-v3','release-v3.1',OPERATING_RELEASE,INTEGRATED_RELEASE) if published in (INTEGRATED_RELEASE,REVIEW_RELEASE) else ('release-v3',)
  for version in dict.fromkeys((*history,published)):
   for p in files(EVAL/version):
    rel=p.relative_to(EVAL/version)
    if version in (OPERATING_RELEASE,INTEGRATED_RELEASE) and rel.parts[0]=='jobs' and p.name not in ('result.json','scorecard.json','reward.txt','config.json'):continue
    if p.suffix in ('.json','.xlsx','.md','.py','.toml','.csv','.txt','.htm','.yaml','.sh') or rel.parts[0]=='DCFEval' or rel.parts[:2]==('frontier','tasks'):
     add(z,p,Path('evaluation')/Path(version)/rel)
  for folder in ['controls','runs']:
   for p in files(EVAL/folder):
    if (folder=='runs' and p.relative_to(EVAL/'runs').parts[0].startswith(('v3-','revision-','v41-')) and p.name in ('lock.json','manifest.json','test-stdout.txt')) or (folder=='controls' and p.parent==EVAL/'controls' and p.suffix=='.xlsx') or p.name in ('result.json','reward.txt','config.json','scorecard.json','results.json','preflight.json','output.xlsx','trajectory.json'):
     add(z,p,Path('evaluation')/p.relative_to(EVAL))
  for p in files(OLD/'DCFEval')+[OLD/'preflight.json',next((OLD/'runs/reference/jobs').glob('*/config.json'))]:
   add(z,p,Path('evaluation/frozen/intel12')/p.relative_to(OLD))
  for series in ('deepseek-48turns','gpt56-sol-48turns'):
   folder=OLD/'runs'/series
   for p in files(folder):
    if p.name in ('preflight.json','result.json','output.xlsx','scorecard.json','reward.txt','trajectory.json'):
     add(z,p,Path('evaluation/frozen/intel12')/p.relative_to(OLD))
  for p in files(OLD/'regrades/intel12-contract-v3'):
   if p.suffix in ('.py','.md') or p.name in ('preflight.json','results.json','deepseek.json','gpt56.json'):add(z,p,Path('evaluation/frozen/intel12')/p.relative_to(OLD))
  for p in files(PILOT/'agent')+files(PILOT/'rules')+files(PILOT/'reports')+[PILOT/'instance.json',PILOT/'work/low.xlsx',PILOT/'freeze.json',PILOT/'results.json',PILOT/'selection.json',PILOT/'discard.json']:
   add(z,p,Path('evaluation/frozen/disney05')/p.relative_to(PILOT))
  add(z,PILOT/'agent/K24.htm','evaluation/frozen/disney-hulu-evidence/dis-20240928.htm')
  for p in files(OLD.parent/'reviewer'):add(z,p,Path('evaluation/frozen/intel12/reviewer')/p.name)
 with zipfile.ZipFile(output) as z:assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))
 print(output,output.stat().st_size)
if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--output',type=Path,default=dest)
 run(parser.parse_args().output)
