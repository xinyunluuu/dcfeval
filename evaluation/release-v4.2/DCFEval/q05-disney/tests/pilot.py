"""Independent numeric model; all behavioral observations come from real spreadsheet recalculations."""
import json,re,math,subprocess,sys,shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from collections import defaultdict

def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def close(x,y,e=1e-4):return type(x) in (int,float) and type(y) in (int,float) and math.isfinite(x) and math.isfinite(y) and abs(x-y)<=e
M=[f'P{i:02}' for i in range(1,13)]
U=[chr(66+i)+'12' for i in range(12)];R=[chr(66+i)+'14' for i in range(6)];F=[chr(66+i)+'5' for i in range(6)]
EV,EQ,PX='B7','B8','B9'; ALL=U+R+F+[EV,EQ,PX]
def eps(k):return 1e-6 if k==PX else 1e-4
def support(d):
 rows=[r for r in d['history'] if tuple(r[1:4])==('Domestic','summer','direct')]
 return {r[0] for r in rows}, sorted(r[5]/r[4] for r in rows)
def project(v,sold):
 hotel=sum(sold)*v['price']/1e6;other=v['group']-v['rooms']*v['occ']*v['yield24']/1000
 rev=[]
 for i in range(6):
  if i: hotel*=1+(v['g'] if i==5 else v['hotel_g'])
  other*=1+(v['g'] if i==5 else v['other_g'])
  rev.append(hotel+other)
 return rev
def cash(v,revs):
 prev=v['group'];flow=[]
 for r in revs:
  e=r*v['margin'];flow.append(e-max(e,0)*v['tax']+r*(v['da']-v['capex'])-(r-prev)*v['nwc']);prev=r
 return flow
def discount(v,cf):
 w=v['wacc'];return sum(x/(1+w)**i for i,x in enumerate(cf[:5],1))+cf[-1]/(w-v['g'])/(1+w)**5
def bridge(v):return v['cash']+v['invest']-v['debt1']-v['debt2']-v['nci']
def gold(v):
 units=[min(v[m+'.gross']-v[m+'.closed'],v[m+'.firm']+v['rate']*v[m+'.leads']) for m in M]
 rev=project(v,units);cf=cash(v,rev);e=discount(v,cf);q=e+bridge(v)
 return dict(zip(ALL,units+rev+cf+[e,q,q/v['shares']]))
def truth(d):
 return {**{k:f['value'] for k,f in d['facts'].items()},**d['policy'],**{m['period']+'.'+k:m[k] for m in d['months'] for k in ('gross','closed','firm','leads')}}
def bindings(book):
 cand=defaultdict(dict); conflicts=set()
 if 'Map' in book:
  for k,ref,src,cite in book['Map'].iter_rows(min_row=2,max_col=4,values_only=True):
   if not isinstance(ref,str) or '!' not in ref:continue
   s,a=ref.rsplit('!',1);s=s.strip("'");a=a.replace('$','').upper()
   if s not in book or not re.fullmatch(r'[A-Z]{1,3}[1-9]\d*',a):continue
   val=book[s][a].value
   if type(val) not in (float,int) or not math.isfinite(val):continue
   cand[k][s,a]=(val,str(src),str(cite))
 count=defaultdict(set)
 for k,ls in cand.items():
  for addr in ls:count[addr].add(k)
 return {k:(addr,*ls[addr]) for k,ls in cand.items() if len(ls)==1 for addr in ls if len(count[addr])==1}
def score(path,d,target):
 b=load_workbook(path);bind=bindings(b);v={k:x[1] for k,x in bind.items()};T=truth(d)
 ids,(lo,hi)=support(d);t=v.get('rate');anchor=bind.get('rate',(None,None,'',''))
 basis=anchor[2].lower()=='cohorts' and set(re.findall(r'C\d+',anchor[3]))==ids
 legal=type(t) in (float,int) and lo-1e-9<=t<=hi+1e-9
 T['rate']=t if legal else lo
 def plus(k,x):return v.get(k,T.get(k,0))+x
 mid=(lo+hi)/2
 scenarios={'base':{},'peak':{'P10.leads':plus('P10.leads',3000)},'slack':{'P09.leads':plus('P09.leads',3000)},
            'closure':{'P10.closed':plus('P10.closed',2500)},'rate':{'rate':mid if not close(t,mid,1e-8) else hi},
            'wacc':{'wacc':plus('wacc',.01)},'growth':{'g':plus('g',-.01)},'cash':{'cash':plus('cash',123)},'shares':{'shares':plus('shares',5)}}
 form={k:'Out' in b and b['Out'][k].data_type=='f' for k in ALL}
 obs={};missing={}; exp={s:gold({**T,**edit}) for s,edit in scenarios.items()}
 with TemporaryDirectory() as tmp:
  root=Path(tmp);out=root/'out';out.mkdir();paths=[]
  for s,edit in scenarios.items():
   absent=set(edit)-bind.keys()
   if absent:missing[s]=sorted(absent);continue
   fresh=load_workbook(path)
   for k,x in edit.items():
    tab,a=bind[k][0];fresh[tab][a]=x
   p=root/(s+'.xlsx');fresh.save(p);paths.append(p)
  subprocess.run(['soffice','-env:UserInstallation='+(root/'profile').as_uri(),'--headless','--convert-to','xlsx:Calc MS Excel 2007 XML','--outdir',str(out),*map(str,paths)],check=True,capture_output=True,timeout=180)
  for p in paths:
   ready=load_workbook(out/p.name,data_only=True)
   for k,x in scenarios[p.stem].items():
    tab,a=bind[k][0];assert close(ready[tab][a].value,x,1e-8)
   obs[p.stem]={k:ready['Out'][k].value if 'Out' in ready else None for k in ALL}
  shutil.copyfile(out/'base.xlsx',target.with_suffix('.xlsx'))
 base=obs['base'];checks={}
 def add(axis,label,points,fn):
  try: ok=bool(fn())
  except (ArithmeticError,KeyError,TypeError,ValueError):ok=False
  checks[label]=dict(axis=axis,possible=points,earned=points if ok else 0)
 def vs(s):return {**v,**scenarios[s]}
 def o(s,ks):return [obs[s][k] for k in ks]
 def delta(s,k):return obs[s][k]-base[k]
 def live(s,k):return form[k] and abs(delta(s,k))>eps(k)
 def deq(s,k):return close(delta(s,k),exp[s][k]-exp['base'][k],eps(k))
 def pattern(s):return all(form[k] and deq(s,k) for k in ALL)
 def srcmatch(k,st):
  st=' '.join(st.lower().split());f=d['facts'][k];row=f['source'].split(' | ')[-1].lower()
  validrow=row in st
  if k=='group' and close(v[k],f['value'],1e-8):
   validrow=validrow or bool(re.fullmatch(r'consolidated statements of income\s*[^a-z0-9]+\s*revenues(?:\s+fy2024)?',st))
  if k in ('rooms','occ'):validrow=row.split(' (')[0] in st and 'domestic' in st
  if k=='shares':validrow='september 28, 2024' in st and 'shares' in st
  section=('domestic' in st if k in ('rooms','occ') else
    ('income statement' in st or 'statements of income' in st) if k=='group' else
    ('equity' in st or 'equities' in st) if k=='shares' else 'balance sheet' in st)
  if k=='debt2' and 'current portion' in st:return False
  years=set(re.findall(r'(?<![0-9])(?:20[12][0-9]|fy[12][0-9])(?![0-9])',st))
  if years and not years.issubset({'fy24','2024'}):return False
  if k=='shares':
   validrow='september 28, 2024' in st and ('shares' in st or 'shareholders' in st or 'equity' in st)
  return validrow and section
 for k,f in d['facts'].items():
  n=2 if k=='group' else 1
  add('事实',k+'.value',n,lambda:close(v[k],f['value'],1e-8))
  add('事实',k+'.source',n,lambda:re.sub(r'\.(?:html?|txt)$','',bind[k][2],flags=re.I).upper()=='K24' and srcmatch(k,bind[k][3]))
 add('假设','cohort_ids',3,lambda:basis);add('假设','eligible_rate',3,lambda:legal)
 add('假设','capital_and_operating_policy',4,lambda:all(close(v[k],x,1e-8) for k,x in d['policy'].items()))
 add('假设','monthly_feasibility',5,lambda:all(T[m+'.firm']-1e-4<=base[u]<=min(T[m+'.gross']-T[m+'.closed'],T[m+'.firm']+t*T[m+'.leads'])+1e-4 for m,u in zip(M,U)))
 for i,k in enumerate(R):
  add('条件计算','revenue.'+k,1,lambda:live('slack',k) and all(close(obs[s][k],project(vs(s),o(s,U))[i]) for s in ('base','slack')))
 for i,k in enumerate(F):
  add('条件计算','fcff.'+k,2,lambda:live('slack',k) and all(close(obs[s][k],cash(vs(s),o(s,R))[i]) for s in ('base','slack')))
 add('条件计算','discount',8,lambda:live('wacc',EV) and all(close(obs[s][EV],discount(vs(s),o(s,F))) for s in ('base','wacc','growth')))
 add('条件计算','bridge',5,lambda:live('cash',EQ) and all(close(obs[s][EQ],obs[s][EV]+bridge(vs(s))) for s in ('base','cash')))
 add('条件计算','division',4,lambda:live('shares',PX) and all(close(obs[s][PX],obs[s][EQ]/vs(s)['shares'],eps(PX)) for s in ('base','shares')))
 for k in F+[EV,EQ,PX]:
  s='slack' if k in F else {EV:'wacc',EQ:'cash',PX:'shares'}[k]
  add('最终估值','level_and_delta.'+k,1 if k in F else 3,lambda:basis and legal and live(s,k) and close(base[k],exp['base'][k],eps(k)) and deq(s,k))
 for s in ('peak','slack','closure'):
  add('联动',s,3,lambda:pattern(s))
 add('联动','rate',3,lambda:live('rate',U[8]) and deq('rate',U[8]) and live('rate',R[0]) and close(delta('rate',R[0]),sum(delta('rate',k) for k in U)*v['price']/1e6))
 add('联动','wacc',3,lambda:live('wacc',EV) and delta('wacc',EV)<0 and all(close(delta('wacc',k),0) for k in U+R+F) and close(obs['wacc'][EV],discount(vs('wacc'),o('wacc',F))))
 ax={a:sum(z['earned'] for z in checks.values() if z['axis']==a) for a in ('事实','假设','条件计算','最终估值','联动')}
 assert [sum(z['possible'] for z in checks.values() if z['axis']==a) for a in ax]==[20,15,35,15,15]
 misses={s:[k for k in ALL if s not in obs or not close(obs[s][k],row[k],eps(k))] for s,row in exp.items()}
 active=any(form[k] and type(base[k]) in (float,int) and type(obs[s][k]) in (float,int) and abs(delta(s,k))>eps(k) for s in obs for k in F+[EV,EQ,PX])
 raw=ax.copy()
 if not active:ax=dict.fromkeys(ax,0)
 gates=dict(live=active,formulas=all(form.values()),five_axes=sum(ax.values())==100,all_scenarios=not any(misses.values()))
 save(target,dict(axes=ax,total=sum(ax.values()),passed=all(gates.values()),gates=gates,raw=raw,checks=checks,observed=obs,gold=exp,
                  missing=missing,mismatches=misses,edits=scenarios,rate=t,band=[lo,hi],source_ids=sorted(ids)))
if __name__=='__main__':
 score(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text()),Path(sys.argv[3]))
