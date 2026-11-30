"""Gate paid trials on a complete Harbor Oracle cohort; field-level audits, one paid attempt per task/model."""
import argparse,copy,getpass,hashlib,json,os,subprocess,sys,tomllib
from pathlib import Path
from datetime import datetime,timezone
from task_names import TASK_NAMES
ROOT=Path(__file__).resolve().parents[1]; D=ROOT/'DCFEval'; EVAL=ROOT/'evaluation'
OLD=ROOT.parent/'intel-altera-dcf-v2/harbor';H=Path.home()/'.local/share/harbor-0.27.0/bin/harbor'
if (EVAL/'frozen/intel12').is_dir():OLD=EVAL/'frozen/intel12'
ENV={k:v for k,v in os.environ.items() if not any(t in k.lower() for t in ('secret','proxy','password','api_key','token','api_base'))}
ENV.update(HARBOR_TELEMETRY='off',LITELLM_LOCAL_MODEL_COST_MAP='True',PYTHONDONTWRITEBYTECODE='1',DOCKER_HOST='unix://'+str(Path.home()/'Library/Containers/com.docker.docker/Data/docker.raw.sock'))
ROUTES={'ds':'deepseek-48turns','gpt':'gpt56-sol-48turns'}
def j(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def hashes(p):return {str(x.relative_to(p)):sha(x) for x in sorted(p.rglob('*')) if x.is_file()}
def save(p,d):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def cli(args,env=ENV):return subprocess.check_output(list(map(str,args)),env=env,cwd=ROOT,text=True)
def now():return datetime.now(timezone.utc).isoformat()
def cmd(role,job,task=None):
 a=[str(H),'run','-p','DCFEval','-e','docker','-o','evaluation/runs','--job-name',job,'-a','oracle' if role=='oracle' else 'terminus-2','-n','1','-k','1','-r','0','--no-force-build']
 if task:a+=['--include-task-name',task]
 if role!='oracle':
  ctrl=j(OLD/'runs'/ROUTES[role]/'preflight.json')['resolved_job']['agents'][0]
  a+=['-m',ctrl['model_name'],'--base-url',ctrl['base_url'],'--api-key-name',ctrl['model_api_key_name'],'--api-format',ctrl['model_api_format']]
  for k,v in ctrl['kwargs'].items():a+=['--ak',k+'='+(v if isinstance(v,str) else json.dumps(v,separators=(',',':')))]
 return a
def validated_config(role,command):
 oracle=role=='oracle'
 ctrl=(j(next((OLD/'runs/reference/jobs').glob('*/config.json'))) if oracle else j(OLD/'runs'/ROUTES[role]/'preflight.json')['resolved_job'])
 env=ENV.copy()
 if not oracle:env[ctrl['agents'][0]['model_api_key_name']]='audit-placeholder'
 cur=json.loads(cli(command+['--print-config'],env))
 diff={k:[ctrl[k],v] for k,v in cur.items() if ctrl[k]!=v}
 assert set(diff)<={'job_name','jobs_dir','datasets'},list(diff)
 before,after=ctrl['datasets'][0],cur['datasets'][0]
 assert {k for k in before if before[k]!=after[k]}<={'path','task_names'}
 return cur,diff
def trials(job):
 return {r['task_name']:dict(reward=(r.get('verifier_result') or {}).get('rewards',{}).get('reward'),error=(r.get('exception_info') or {}).get('exception_type'),
              path=str(f.parent.relative_to(ROOT)),valid=r.get('reward_valid'),checksum=r['task_checksum'])
    for f in (EVAL/'runs'/job).glob('*/result.json') for r in [j(f)]}
def audit(role):
 historical=j(OLD/'runs/deepseek-48turns/preflight.json'); old=j(OLD/'preflight.json')
 tasks=sorted(x for x in D.iterdir() if x.is_dir());assert len(tasks)==12
 altera=D/TASK_NAMES['intel-altera-v2']
 assert hashes(altera)==historical['task_files']
 installed=H.parents[1]/'lib/python3.12/site-packages/harbor'
 versions=cli([H.parent/'python','-c',"import importlib.metadata as m;print(m.version('harbor'),m.version('litellm'))"]).strip()
 assert versions==historical['package_versions']
 for rel,digest in historical['templates'].items():assert sha(installed/'agents/terminus_2'/rel)==digest
 images={TASK_NAMES.get(k,k):v for k,v in j(EVAL/'audits/images.json').items()}
 assert set(images)=={t.name for t in tasks}
 for t in tasks:
  conf=tomllib.loads((t/'task.toml').read_text()); c0=tomllib.loads((altera/'task.toml').read_text())
  for sec in ('environment','verifier'):
   assert {k:v for k,v in conf[sec].items() if k not in ('docker_image','environment')}=={k:v for k,v in c0[sec].items() if k not in ('docker_image','environment')}
  assert conf['agent']==c0['agent']
  for typ,folder in [('agent','environment'),('verifier','tests')]:
   tag,img=images[t.name][typ];assert cli(['docker','image','inspect',tag,'--format','{{.Id}}']).strip()==img
   assert (t/folder/'docker-compose.yaml').read_bytes()==(altera/folder/'docker-compose.yaml').read_bytes()
 configs={};commands={};diffs={}
 if role=='oracle':
  commands['oracle']=cmd('oracle','oracle-all12');configs['oracle'],diffs['oracle']=validated_config('oracle',commands['oracle'])
 else:
  saved=j(EVAL/'audits/oracle.json')
  assert saved['task_hashes']=={t.name:hashes(t) for t in tasks} and saved['images']==images
  proof=trials('oracle-all12');assert len(proof)==12 and all(p['reward']==1 and not p['error'] for p in proof.values()),proof
  save(EVAL/'audits/oracle-receipts.json',proof)
  for model in ROUTES:
   for t in tasks:
    if t==altera:continue
    job=model+'-'+t.name
    commands[job]=cmd(model,job,t.name);configs[job],diffs[job]=validated_config(model,commands[job])
  for t in tasks:
   if t==altera:continue
   a,b=[copy.deepcopy(configs[m+'-'+t.name]) for m in ROUTES]
   a.pop('job_name');b.pop('job_name');ag=a.pop('agents')[0];bg=b.pop('agents')[0];assert a==b
   kw=ag.pop('kwargs');kw2=bg.pop('kwargs')
   for k in ('model_name','base_url','model_api_key_name'):ag.pop(k);bg.pop(k)
   assert ag==bg
   c=kw.pop('llm_call_kwargs');c2=kw2.pop('llm_call_kwargs');assert kw==kw2
   assert c.pop('max_tokens')==c2.pop('max_completion_tokens')==16384
   assert c.pop('extra_body')['thinking']['type']=='disabled' and c2.pop('reasoning_effort')=='none' and c==c2
 fields=historical['field_by_field'].copy()
 fields.update(models='oracle only' if role=='oracle' else {m:j(OLD/'runs'/p/'preflight.json')['resolved_job']['agents'][0]['model_name'] for m,p in ROUTES.items()},instance_set=[t.name for t in tasks if role=='oracle' or t!=altera],user_prompt={t.name:sha(t/'instruction.md') for t in tasks},evidence_rendering={t.name:hashes(t/'environment/materials') for t in tasks},rubric='per-instance frozen verifier hashes; q12 original Harbor reward and historical offline v3 rubric',penalty_scale='binary Harbor pass; separate 20/15/35/15/15 diagnostic axes',workflow_and_memory='new isolated workspace per trial; no shared memory, no resume',randomization='fixed published instances, one attempt per model per new task, no quality retries')
 if role=='oracle':fields.update(system_prompt=None,tool_exposure='copy Oracle workbook inside isolated environment; independent verifier',skill_autonomy_and_limits=None,temperature=None,token_limits=0)
 fields.update(skill_index=[],trigger_visibility=[],judge_model=None,images=images)
 data=dict(status='passed',utc=now(),intended_change=('instance set only vs original Oracle job' if role=='oracle' else 'same instance; model + mandated provider route only. Interleaved sequential execution.'),field_by_field=fields,
   historical_controls={m:sha(OLD/'runs'/p/'preflight.json') for m,p in ROUTES.items()},task_hashes={t.name:hashes(t) for t in tasks},images=images,configs=configs,diffs_vs_historical=diffs,commands=commands,
   original_templates=historical['templates'],versions=versions)
 save(EVAL/'audits'/(role+'.json'),data);return commands
def run(command,job,env,key=None):
 if (EVAL/'runs'/job).exists():raise RuntimeError('existing job, preserve: '+job)
 log=EVAL/'runs'/(job+'.log')
 with log.open('w') as f,subprocess.Popen(command,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as p:
  for line in p.stdout:f.write(line.replace(key,'[REDACTED]') if key else line);f.flush()
  code=p.wait()
 results=trials(job);print(now(),job,'exit',code,results,flush=True)
 if key:
  for path in (EVAL/'runs'/job).rglob('*'):
   if path.is_file() and path.suffix in ('.txt','.log','.json','.jsonl','.cast','.yaml'):
    data=path.read_bytes()
    if key.encode() in data:path.write_bytes(data.replace(key.encode(),b'[REDACTED]'))
 if not results:raise RuntimeError('no completed trial artifacts: '+job)
 return results
def main():
 parser=argparse.ArgumentParser();parser.add_argument('role',choices=['oracle','paid']);parser.add_argument('--audit-only',action='store_true');args=parser.parse_args()
 commands=audit(args.role)
 print('Preflight passed:',args.role,flush=True)
 if args.audit_only:return
 if args.role=='oracle':
  r=run(commands['oracle'],'oracle-all12',ENV)
  assert len(r)==12 and all(x['reward']==1 and x['error'] is None for x in r.values()),r
  save(EVAL/'audits/oracle-receipts.json',r);return
 cred={}
 for m,var in [('ds','DEEPSEEK_API_KEY'),('gpt','SHUBIAOBIAO_API_KEY')]:
  key=os.environ.get(var) or getpass.getpass(var+' (hidden): ').strip()
  assert key;cred[m]=(var,key)
 blocked={}
 for t in sorted(x.name for x in D.iterdir() if x.name.startswith('q') and x.name!=TASK_NAMES['intel-altera-v2']):
  for m in ROUTES:
   job=m+'-'+t;var,key=cred[m]
   if m in blocked:continue
   if (EVAL/'runs'/job).exists():
    r=trials(job);assert list(r)==[t],('unfinished existing attempt',job)
    continue
   r=run(commands[job],job,{**ENV,var:key},key)
   receipt=next(iter(r.values()))
   details=j(ROOT/receipt['path']/'result.json').get('exception_info') or {}
   reason=str(details.get('exception_message','')).lower()
   if receipt['error'] in ('AgentAuthenticationError','AuthenticationError','ModelNotFoundError') or (receipt['error'] and any(x in reason for x in ('insufficient balance','insufficient_quota','invalid api key','payment required'))):
    blocked[m]=dict(job=job,error=receipt['error'],reason=reason[:300].replace(key,'[REDACTED]'))
    save(EVAL/'audits/provider-blockers.json',blocked)
    print('Provider access failure:',m,flush=True)
 if blocked:raise RuntimeError('remaining provider-specific jobs blocked; see manifest')
if __name__=='__main__':main()
