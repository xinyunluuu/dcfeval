from pathlib import Path
import json
from zipfile import BadZipFile
from pilot import score
r=Path('/logs/verifier');r.mkdir(exist_ok=True,parents=True);p=Path('/app/output.xlsx')
try:
 score(p,json.loads(Path('/tests/instance.json').read_text()),r/'scorecard.json')
 data=json.loads((r/'scorecard.json').read_text())
except (FileNotFoundError,BadZipFile) as e:
 if isinstance(e,FileNotFoundError) and p.exists():raise
 data=dict(axes=dict.fromkeys(('事实','假设','条件计算','最终估值','联动'),0),total=0,passed=False,reason='missing or invalid workbook')
data['reward']=int(data['passed']);(r/'scorecard.json').write_text(json.dumps(data,ensure_ascii=False,indent=2));(r/'reward.txt').write_text(str(data['reward'])+'\n')
