"""Watch the explicitly authorized 22 trials and derive offline comparable scorecards."""
import time,traceback
from regrade_remaining import remaining
from summary import main as summary,ROOT,rows
from report import report
from pathlib import Path
import json
def completed_jobs():
 out=set()
 for f in (ROOT/'runs').glob('*-q*/result.json'):
  try:d=json.loads(f.read_text())
  except json.JSONDecodeError:continue
  if d.get('finished_at') and list(f.parent.glob('*/result.json')):out.add(f.parent.name)
 return out
last=None
while True:
 done=completed_jobs()
 if done!=last:
  remaining();summary();report()
  print('Complete receipts:',len(done),flush=True);last=done
 if len(done)==22:break
 time.sleep(20)
