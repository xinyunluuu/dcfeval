"""Re-score all submitted new workbooks, and preserve explicit original zero for missing submissions."""
from regrade_spans import run,ROOT,j,save,BASE
from pathlib import Path
import sys
def remaining():
 progress={}
 for n in range(1,12):
  t=next((ROOT/'DCFEval').glob(f'q{n:02}-*'))
  for m in ('ds','gpt'):
   job=m+'-'+t.name;source=ROOT/'runs'/job
   trial=next(source.glob('*/result.json'),None)
   if not trial:continue
   card=trial.parent/'verifier/scorecard.json'
   if n==5:
    progress[job]={'status':'unchanged hotel verifier','source':str(card.relative_to(ROOT))};continue
   if not (trial.parent/'artifacts/app/output.xlsx').is_file():
    progress[job]={'status':'no submitted workbook','source':str(trial.relative_to(ROOT))};continue
   run(job)
   score=next((BASE/'jobs'/job).glob('*/verifier/scorecard.json'))
   progress[job]=dict(status='Harbor jobs regrade',source=str(card.relative_to(ROOT)),revised=str(score.relative_to(ROOT)),score=j(score).get('total'),reward=j(score).get('reward'))
 save(BASE/'progress.json',progress)
if __name__=='__main__':remaining()
