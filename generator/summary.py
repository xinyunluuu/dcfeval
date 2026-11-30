from pathlib import Path
import json,csv,sys,statistics
from task_names import LEGACY_TASK_NAMES
ROOT=Path(__file__).resolve().parents[1];R=ROOT/'runs';OLD=ROOT.parent/'intel-altera-dcf-v2/harbor'
if (ROOT/'frozen/intel12').is_dir():OLD=ROOT/'frozen/intel12'
ZH=['财报事实','经营假设','条件计算','最终估值','联动']
AXES=['facts','assumptions','conditional','outcomes','editable']
NAMES=['Activision 全年可比基数','预收合同的履约与收现','数据中心融资租赁','Intelligent Cloud 增长与产能','酒店装修与间夜','Hulu 订阅节奏','内容制作摊销与付款','Hulu 有限期节税','Foundry 内部交易','晶圆厂投资与认证','重组义务与人员节省','Altera 持续经营与股权桥']
def j(p):return json.loads(p.read_text())
def rows():
 out=[]
 for i,title in enumerate(NAMES,1):
  directory=next((ROOT/'DCFEval').glob(f'q{i:02}-*'),None)
  task=LEGACY_TASK_NAMES.get(directory.name,directory.name) if directory else 'intel-altera-v2'
  for m,oldfolder,oldkey in [('ds','deepseek-48turns','deepseek'),('gpt','gpt56-sol-48turns','gpt56')]:
   audit='original trial, offline v3 score' if i==12 else 'new Harbor trial'
   job=(OLD/'runs'/oldfolder/'jobs') if i==12 else R/(m+'-'+task)
   results=list(job.glob('*/*/result.json' if i==12 else '*/result.json'))
   if not results:continue
   f,=results;d=j(f);trial=f.parent;c=trial/'verifier/scorecard.json';score=j(c) if c.exists() else {}
   if i==12:score=j(OLD/'regrades/intel12-contract-v3/results.json')[oldkey]
   source_score=score.get('total')
   original_reward=((d.get('verifier_result') or {}).get('rewards') or {}).get('reward')
   revised=None
   if i<12:
    revised=next((ROOT/'regrade-final/jobs'/(m+'-'+task)).glob('*/verifier/scorecard.json'),None)
    if revised:score=j(revised)
   ax=score.get('axes');ax=list(ax.values()) if ax else None
   reward=score.get('reward',original_reward) if revised else original_reward
   submitted=(trial/'artifacts/app/output.xlsx').is_file()
   exc=(d.get('exception_info') or {}).get('exception_type')
   errors=score.get('absolute_misses',score.get('mismatches',{})).get('base',[])
   missing=score.get('missing',{});checked=score.get('checks',{})
   lost=score.get('lost',[]) if i==12 else [k for k,x in checked.items() if (x[2] if isinstance(x,list) else x.get('earned'))==0]
   out.append(dict(n=i,title=title,model=m,task=task,original_score=source_score,original_reward=original_reward,regraded_path=str(revised.relative_to(ROOT)) if revised else None,score=score.get('total'),axes=ax,reward=reward,submitted=submitted,error=exc,first_base_misses=errors,missing=missing,lost=lost,episodes=(((d.get('agent_result') or {}).get('metadata') or {}).get('n_episodes')),provenance=audit,trial=str(trial.relative_to(ROOT)) if trial.is_relative_to(ROOT) else str(trial),checksum=d['task_checksum']))
 return out
def main():
 data=rows(); (ROOT/'comparison.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 with (ROOT/'逐题成绩.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['题','题目','模型','通过奖励','诊断分',*ZH,'交表','异常','回合','来源','原始奖励','原始诊断分'])
  for r in data:w.writerow([r['n'],r['title'],r['model'],r['reward'],r['score'],*(r['axes'] or [None]*5),r['submitted'],r['error'],r['episodes'],r['provenance'],r['original_reward'],r['original_score']])
 for m in ('ds','gpt'):
  valid=[r for r in data if r['model']==m and r['reward'] is not None]
  if valid:print(m,len(valid),sum(r['reward'] for r in valid),[r['score'] for r in valid])
if __name__=='__main__':main()
