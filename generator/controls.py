"""Private single-error and legal-choice workbooks, never mounted in an agent trial."""
from pathlib import Path
import json,hashlib,subprocess,re,copy
from concurrent.futures import ThreadPoolExecutor
from openpyxl import load_workbook
from grader import value,oracle,OUT,EV,EQ,PX,close
ROOT=Path(__file__).resolve().parents[1];D=ROOT/'DCFEval';EVAL=ROOT/'evaluation';store=EVAL/'controls'
def load(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def edit(t,mode):
 d=load(t/'tests/truth.json');book=load_workbook(t/'solution/reference.xlsx')
 row={r[0].value:r[1].coordinate for r in book['Model'].iter_rows(min_row=2) if r[0].value}
 inp={r[0].value:r[1].coordinate for r in book['Inputs'].iter_rows(min_row=2) if r[0].value}
 inputs=book['Inputs'];model=book['Model']
 def entry(k):return 'Inputs!'+inp[k]
 if mode=='wrong':
  n=d['n']
  # Each negative has one causal formula intervention and retains the downstream formulas.
  key={1:'segment1',2:'move1',3:'bridge',4:'cloudrev1',6:'hulurev1',7:'adj1',8:'bridge',9:'rev1',10:'capacity1',11:'savings1'}[n]
  c=model[row[key]];old=c.value
  addition={1:entry('post') if n==1 else '',2:entry('bill') if n==2 else '',3:entry('lease') if n==3 else '',
   4:'1000',6:entry('arpu')+'*'+entry('adds')+'*6' if n==6 else '',
   7:entry('histprod')+'*'+entry('budget')+'*'+entry('amort') if n==7 else '',
   8:'3300',9:row['inside1'] if n==9 else '',10:entry('basecost')+'*'+entry('unit') if n==10 else '',
   11:entry('staff')+'*'+entry('wage')+'/4' if n==11 else ''}[n]
  c.value='=('+old[1:]+')+'+addition
  diff=[dict(cell='Model!'+c.coordinate,before=old,after=c.value)]
 elif mode=='legal':
  c=inputs[inp['choice']];c.value=2
  ix=next(r for r in book['Map'].iter_rows(min_row=2) if r[1].value=='choice');ix[3].value=d['support_refs']['2'][0]
  diff=[dict(cell='Inputs!'+c.coordinate,after=2),dict(cell='Map!'+ix[3].coordinate,after=ix[3].value)]
 else:
  c=inputs[inp['lease']];r=inputs.max_row+1;inputs.cell(r,1,'Gross finance lease payments');inputs.cell(r,2,34149)
  inputs.cell(r+1,1,'Imputed interest');inputs.cell(r+1,2,7004);c.value=f'=B{r}-B{r+1}'
  ix=next(cells for cells in book['Map'].iter_rows(min_row=2) if cells[2].value=='Inputs!'+c.coordinate)
  ix[1].value='L6948';ix[2].value=f'Inputs!B{r}';book['Map'].append(['MS24','L6954',f'Inputs!B{r+1}',''])
  diff=[dict(operation='choose gross payments less imputed interest instead of direct debt total')]
 p=store/(t.name+'-'+mode+'.xlsx');book.save(p);return p,diff
def main():
 store.mkdir(exist_ok=True);todo={};images=load(EVAL/'audits/images.json'); oracle_audit=load(EVAL/'audits/oracle.json')
 for t in sorted(D.glob('q??-*')):
  if t.name.startswith('q05'):continue
  d=load(t/'tests/truth.json')
  v=value(d);a=oracle(d,v)
  if d['choice']:
   z=oracle(d,{**v,d['choice']:2});assert abs(a[PX]-z[PX])>1e-6
  tests=['wrong']+(['legal'] if d['choice'] else [])+(['equivalent_debt'] if d['n']==3 else [])
  for mode in tests:
   p,change=edit(t,mode);todo[p.stem]=(p,images[t.name]['verifier'][1],mode,change)
 save(store/'preflight.json',dict(common_fields={**oracle_audit['field_by_field'],'models':[],'instance_set':list(todo),'tool_exposure':'pinned separate verifier only; LibreOffice offline','system_prompt':None,'workflow_and_memory':'fresh spreadsheet mutation of frozen Oracle and fresh verifier per control','logging':'per-atom receipts','resume_behavior':'fresh calculation'},oracle_manifest=h(EVAL/'audits/oracle.json'),comparison={n:dict(independent_variable=change,file_sha256=h(p),expected_reward=int(mode!='wrong'),verifier_image=image) for n,(p,image,mode,change) in todo.items()}))
 def trial(item):
  name,(p,image,mode,_)=item;outdir=store/name;outdir.mkdir(exist_ok=True)
  subprocess.run(['docker','run','--rm','--pull','never','--network','none','--entrypoint','/bin/bash','-v',str(p)+':/app/output.xlsx:ro','-v',str(outdir)+':/logs/verifier',image,'/tests/test.sh'],check=True)
  r=load(outdir/'scorecard.json');return name,dict(total=r['total'],reward=r['reward'],axes=r['axes'],expected=int(mode!='wrong'))
 with ThreadPoolExecutor(max_workers=2) as ex:res=dict(ex.map(trial,todo.items()))
 save(store/'results.json',res);assert all(r['reward']==r['expected'] for r in res.values()),res
if __name__=='__main__':main()
