from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,tomllib,json,hashlib
from task_names import TASK_NAMES
ROOT=Path(__file__).resolve().parents[1];EVAL=ROOT/'evaluation'
def run(t):
 e=tomllib.loads((t/'task.toml').read_text());data={}
 for role,folder,conf in [('agent','environment',e['environment']),('verifier','tests',e['verifier']['environment'])]:
  tag=conf['docker_image']
  if t.name not in ('intel-altera-v2',TASK_NAMES['intel-altera-v2']):
   with (EVAL/'audits'/f'build-{t.name}-{role}.log').open('w') as log:
    subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,str(t/folder)],stdout=log,stderr=subprocess.STDOUT,check=True)
  sha=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',tag],text=True).strip()
  data[role]=[tag,sha]
  cmd=['docker','run','--rm','--pull','never','--network','none','--entrypoint','sh',tag,'-c']
  if role=='agent':subprocess.run(cmd+['test ! -e /tests && test ! -e /solution && test -z "$(find /app -iname \'*.xlsx\')"'],check=True)
  files=[p for p in ((t/folder/'materials') if role=='agent' else (t/folder)).iterdir() if p.is_file() and p.name not in ('Dockerfile','docker-compose.yaml')]
  base='/app/materials/' if role=='agent' else '/tests/'
  out=subprocess.check_output(cmd+['sha256sum "$@"','verify',*[base+p.name for p in files]],text=True)
  assert [s.split()[0] for s in out.splitlines()]==[hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
 return t.name,data
with ThreadPoolExecutor(max_workers=3) as ex: result=dict(ex.map(run,sorted((ROOT/'DCFEval').iterdir())))
(EVAL/'audits/images.json').write_text(json.dumps(result,indent=2)+'\n')
