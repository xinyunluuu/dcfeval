"""Replay archived workbooks against one attribution-only change at a time."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

out = Path(__file__).resolve().parent
root = out.parent
case = 'q09-int25'
task = root / 'regrade-final/DCFEval' / case
truth = json.loads((task / 'tests/truth.json').read_text())
src = (task / 'tests/grade.py').read_text()
assert src.count('  if src.upper() in d[\'docs\']:') == 1
patched = src.replace("  if src.upper() in d['docs']:", """  if src.casefold() == 'financial report':
   cites = re.findall(r'(?<![A-Za-z0-9])([A-Za-z0-9]+):(L[0-9]+)\\b', str(why), re.I)
   if len(cites)==1 and cites[0][0].upper() in d['docs'] and cites[0][1].upper()==ref.upper():
    src=cites[0][0].upper()
  if src.upper() in d['docs']:""")
(out/'grade.citation.py').write_text(patched)
assert truth['facts']['shares']['num'] == 4994
line=(root/'source-index/INT25.txt').read_text().splitlines()[4882]
assert '4,994 shares issued and outstanding (4,330 issued and outstanding in 2024)' in line
truth['facts']['shares']['equiv'].append(4883)
(out/'truth.alias.json').write_text(json.dumps(truth))
books = {m:next((root/'runs').glob(m+'-'+case+'/*/artifacts/app/output.xlsx')) for m in ('ds','gpt')}
books.update(oracle=task/'solution/reference.xlsx', negative=root/'controls/q09-int25-wrong.xlsx')
image=json.loads((root/'regrade-final/preflight.json').read_text())['images'][case][-1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
fields=json.loads((root/'regrade-final/preflight.json').read_text())['field_by_field']
fields.update(models=[],judge_model=None,temperature=None,token_limits=0,instance_set=list(books),
              user_prompt='none; same archived submissions',tool_exposure='fixed no-network Docker verifier and LibreOffice',randomization='none',
              logging='separate scorecard per stage and workbook',resume_behavior='one offline run per cell in the comparison')
stages={'original':{},'column':{'grade.py':out/'grade.citation.py'},'column_and_alias':{'grade.py':out/'grade.citation.py','truth.json':out/'truth.alias.json'}}
audit=dict(field_by_field=fields,image=image,workbooks={m:sha(p) for m,p in books.items()},
           stages={s:{k:sha(p) for k,p in patch.items()} for s,patch in stages.items()},
           contrasts=['original -> column: source ID may be read from D for generic Financial Report only when same row B agrees exactly','column -> column_and_alias: register independently verified INT25:L4883 for FY25 shares; identical economics, thresholds and exposure'])
(out/'preflight.json').write_text(json.dumps(audit,indent=2,ensure_ascii=False))
results={}
for stage,patch in stages.items():
 for m,p in books.items():
  dst=out/stage/m;dst.mkdir(parents=True,exist_ok=True)
  args=['docker','run','--rm','--pull','never','--network','none','--entrypoint','/bin/bash','-v',str(p)+':/app/output.xlsx:ro','-v',str(dst)+':/logs/verifier']
  for k,f in patch.items():args+=['-v',str(f)+':/tests/'+k+':ro']
  subprocess.run(args+[image,'/tests/test.sh'],check=True)
  d=json.loads((dst/'scorecard.json').read_text())
  results[stage,m]={k:d[k] for k in ['total','reward','axes','missing']}
  print(stage,m,d['total'],d['reward'],flush=True)
(out/'results.json').write_text(json.dumps({s:{m:results[s,m] for m in books} for s in stages},indent=2))
