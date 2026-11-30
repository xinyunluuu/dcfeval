"""Offline contract for the ten generated families. Only documented Map/Out cells are read."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date
import json,re,math,subprocess,sys
from openpyxl import load_workbook

COL='BCDEFG'
F=[c+'5' for c in COL]; R=[c+'12' for c in COL]; E=[c+'13' for c in COL]; A=[c+'14' for c in COL]; M=[c+'15' for c in COL]
EV,EQ,PX='B7','B8','B9'
OUT=F+[EV,EQ,PX]+R+E+A+M
AX=['facts','assumptions','conditional','outcomes','editable']
def numeric(x):return type(x) in (float,int) and math.isfinite(x)
def close(x,y,t=1e-4):return numeric(x) and numeric(y) and abs(x-y)<=t
def tol(k):return 1e-6 if k==PX else 1e-4
def value(d):return {**{k:x['num']*x['scale'] for k,x in d['facts'].items()},**d['ic']}
def project(d,v):
 ctx={**v,'MIN':min,'MAX':max,'IF':lambda c,a,b:a if c else b}
 for k,x in d['nodes']:ctx[k]=eval(x,{'__builtins__':{}},ctx)
 return ctx
def out_cells(d):
 return OUT+[col+str(row) for row,_,_ in d.get('extra_outputs',[]) for col in COL]
def oracle(d,v):
 x=project(d,v)
 return dict(zip(out_cells(d),[x['fcf'+str(i)] for i in range(1,7)]+[x[k] for k in ('enterprise','equity','price')]+[x[k+str(i)] for k in ('rev','ebit','adj','metric',*(key for _,key,_ in d.get('extra_outputs',[]))) for i in range(1,7)]))
def evidence_keys(document,reference,facts):
 entries={}
 for key,fact in facts.items():
  if fact['doc']!=document:
   continue
  entries[key]={fact['line'],*fact['equiv']}
  parts={p['line'] for p in fact.get('components',[])}
  entries.update({(key,line):{line} for line in parts})
  if parts and re.fullmatch(r'L\d+(?:\s*\+\s*L\d+)+',reference,re.I):
   cited=[int(i) for i in re.findall(r'\d+',reference)]
   if len(cited)==len(parts) and set(cited)==parts:
    return [key]
 single=re.fullmatch(r'L?(\d+)',reference,re.I)
 if single:
  return [key for key,lines in entries.items() if int(single[1]) in lines]
 span=re.fullmatch(r'L?(\d+)\s*[-–—:]\s*L?(\d+)',reference,re.I)
 if span:
  start,end=map(int,span.groups())
  if 0<=end-start<24:
   hits=[key for key,lines in entries.items() if any(start<=line<=end for line in lines)]
   return hits if len(hits)==1 else []
 return []

def parsebook(b,d,split=None):
 items={}
 if 'Map' not in b:return {}
 aliases={}
 if d.get('operating_ledger'):
  from operating_formats import map_aliases
  aliases=map_aliases(b,d)
 rows=b['Map'].iter_rows(min_row=2,max_col=4,values_only=True)
 for index,(src,ref,addr,why) in enumerate(rows,2):
  src=str(src).strip();ref=aliases.get(index,str(ref).strip());addr=str(addr).strip()
  # Canonicalize only redundant source notation; never override a conflicting source.
  src=src.strip()
  src=re.sub(r'\.(?:txt|htm|html)$','',src,flags=re.I)
  if ':' in src:
   owner, qualifier=src.split(':',1)
   if owner.strip().upper() in {*d['docs'],'IC','PLAN','OPS','ENG'} and qualifier.strip().casefold()==ref.casefold():
    src=owner.strip()
  if src.casefold() == 'financial report':
   cites = re.findall(r'(?<![A-Za-z0-9])([A-Za-z0-9]+):(L[0-9]+)\b', str(why), re.I)
   if len(cites)==1 and cites[0][0].upper() in d['docs'] and cites[0][1].upper()==ref.upper():
    src=cites[0][0].upper()
  if src in ('预算','投委会预算','投委会预算.csv') and ref in d['ic']:
   src='IC'
  if src.casefold()==ref.casefold() and ref in d['ic'] and re.fullmatch(
      r'(?:投委会预算\.csv|IC)\s*:\s*'+re.escape(ref),str(why or '').strip(),re.I):
   src='IC'
  if '!' not in addr:continue
  tab,a=addr.rsplit('!',1);tab=tab.strip("'");a=a.replace('$','').upper()
  if tab not in b or not re.fullmatch(r'[A-Z]{1,3}[1-9]\d*',a):continue
  val=b[tab][a].value
  if not numeric(val):continue
  if src.upper() in ('IC','PLAN','OPS','ENG') and ref in d['ic']:
   keys=[ref] if src.upper()==d.get('input_sources',{}).get(ref,src.upper()) else []
  else:
   keys=evidence_keys(src.upper(),ref,d['facts'])
  if d['n']==3 and src.upper()=='MS24' and ref.upper() in ('L6948','6948','L6954','6954'):
   keys=['lease_gross' if '6948' in ref else 'lease_interest']
  for k in keys:items.setdefault(k,{})[(tab,a)]=(val,str(why or ''))
 out={k:(list(y)[0],*list(y.values())[0]) for k,y in items.items() if len(y)==1}
 if d['n']==3 and 'lease' not in out and 'lease_gross' in out and 'lease_interest' in out:
  gross,interest=out['lease_gross'],out['lease_interest']
  if gross[0]!=interest[0]:
   out['lease']=(gross[0],gross[1]-abs(interest[1]),'derived gross less imputed interest')
   del out['lease_gross']
 unique={k:z for k,z in out.items() if sum(w[0]==z[0] for w in out.values())==1}
 if split is not None:
  for key,fact in d['facts'].items():
   parts=[(key,p['line']) for p in fact.get('components',[])]
   if key not in items and parts and all(part in unique for part in parts):
    split[key]=[unique[part] for part in parts]
 return {k:z for k,z in unique.items() if isinstance(k,str)}

def verification(path,d):
 b=load_workbook(path);split={};bind=parsebook(b,d,split);fixed=value(d)
 totals={k:sum(part[1] for part in group) for k,group in split.items()}
 own={**fixed,**{k:x[1] for k,x in bind.items()},**totals}
 outputs=out_cells(d)
 derived={}
 parts=('q1','q2','q3','q4','after')
 if d['n']==2 and 'opening' not in bind and all(k in bind for k in parts):
  own['opening']=sum(own[k] for k in parts)
  derived['opening']=list(parts)
 choice=d['choice'];allowed=True;proof=True
 bounds=None
 if choice:
  sel=bind.get(choice,(None,None,''));allowed=sel[1] in (1,2)
  if d.get('bounded_choice'):
   evidence=d['bounded_choice']
   expected=project(d,fixed)
   bounds=(expected['choice_min'], expected['choice_max'])
   allowed=numeric(sel[1]) and bounds[0]-1e-9<=sel[1]<=bounds[1]+1e-9
   tokens=set(re.findall(r'\b[A-Z]+:[A-Z0-9_-]+\b',sel[2].upper()))
   proof=allowed and set(evidence['citations'])<=tokens
  elif d.get('continuous_anchor'):
   weight=sel[1]
   allowed=numeric(weight) and 0<=weight<=1
   refs=set(re.findall(r'(?<![A-Za-z0-9])(?:MS24|MSQ4):L[0-9]+(?![A-Za-z0-9])',sel[2].upper()))
   annual=bool(refs.intersection(d['support_refs']['1']))
   quarterly=bool(refs.intersection(d['support_refs']['0']))
   proof=allowed and (weight==0 or annual) and (weight==1 or quarterly)
  else:
   proof=allowed and any(tag.lower() in sel[2].lower() for tag in d['support_refs'][str(int(sel[1]))])
  if allowed:fixed[choice]=sel[1]
 if 'Out' not in b:return empty('missing public Out')
 flags={k:b['Out'][k].data_type=='f' for k in outputs}
 cases={'base':{},'capital':{'wacc':fixed['wacc']+.01},'terminal':{'g':fixed['g']-.01},
        'equitycash':{'cash':fixed['cash']+137},'denominator':{'shares':fixed['shares']+20},'margin_test':{'margin':fixed['margin']-.03}}
 for j,(k,delta) in enumerate(d['probes']):cases['business'+str(j)]={k:fixed[k]+delta}
 for name,edits in d.get('additional_business_scenarios',{}).items():
  cases['business_'+name]=edits
 if choice:
  if bounds:
   switch=bounds[0] if fixed[choice]>=sum(bounds)/2 else bounds[1]
  else:
   switch=(0 if fixed[choice]>=.5 else 1) if d.get('continuous_anchor') else 3-fixed[choice]
  cases['switch']={choice:switch}
 # Every component must drive the same aggregate change when changed alone.
 variants={scenario:[scenario] for scenario in cases}
 part_overrides={}
 for scenario,edits in list(cases.items()):
  for key in sorted(edits.keys() & split.keys()):
   for index in range(1,len(split[key])):
    label=f'{scenario}.{key}.part{index+1}'
    cases[label]=edits
    variants[scenario].append(label)
    part_overrides[label]=(key,index)
 refs={s:oracle(d,{**fixed,**edits}) for s,edits in cases.items()}
 avail={};missing={};interventions={}
 for scenario,edits in cases.items():
  absent=sorted(set(edits)-bind.keys()-split.keys())
  if absent:
   missing[scenario]=absent
   continue
  targets={}
  override=part_overrides.get(scenario)
  for key,new in edits.items():
   if key in split:
    index=override[1] if override and override[0]==key else 0
    address,original,_=split[key][index]
    targets[address]=original+new-totals[key]
   else:
    address,_,basis=bind[key]
    targets[address]=new+(abs(bind['lease_interest'][1]) if key=='lease' and basis=='derived gross less imputed interest' else 0)
  interventions[scenario]=targets
 with TemporaryDirectory() as temp:
  root=Path(temp);dest=root/'recalc';dest.mkdir();paths=[]
  for scenario,targets in interventions.items():
   bb=load_workbook(path)
   for (tab,cell),new in targets.items():
    bb[tab][cell]=new
   p=root/(scenario+'.xlsx');bb.save(p);paths.append(p)
  subprocess.run(['soffice','-env:UserInstallation='+(root/'profile').as_uri(),'--headless','--convert-to','xlsx:Calc MS Excel 2007 XML','--outdir',str(dest),*map(str,paths)],capture_output=True,check=True,timeout=260)
  for p in paths:
   bb=load_workbook(dest/p.name,data_only=True)
   for (tab,cell),new in interventions[p.stem].items():
    assert close(bb[tab][cell].value,new,1e-8)
   avail[p.stem]={k:bb['Out'][k].value for k in outputs}
 cash_layout=None
 if d.get('q10_cash_layout'):
  from operating_formats import reconcile_q10_cash
  cash_layout=reconcile_q10_cash(avail,own,cases,COL,flags,close)
 checks={}
 def add(axis,k,pts,test):
  try:ok=bool(test())
  except (KeyError,TypeError,OverflowError,ValueError,ZeroDivisionError):ok=False
  checks[k]=[axis,pts,pts if ok else 0]
 base=avail['base'];probe=[s for s in variants if s.startswith('business') or s=='switch']
 def delta(s,k):return avail[s][k]-base[k]
 def proper(s,k):return flags[k] and close(delta(s,k),refs[s][k]-refs['base'][k],tol(k))
 def live(s,k):return flags[k] and abs(delta(s,k))>tol(k)
 def full(s,keys):return all(proper(variant,k) for variant in variants[s] for k in keys)
 for k,p in d['fpoints'].items():
  def sourced():return k in bind or k in derived or k in split
  def correct_fact():
   return sourced() and close(own[k],fixed[k],1e-8) and all(
       close(item[1],part['value'],1e-8)
       for item,part in zip(split.get(k,[]),d['facts'][k].get('components',[])))
  add('facts',k+'.evidence',p/2,sourced)
  add('facts',k+'.value',p/2,correct_fact)
 add('assumptions','valuation_policy',5,lambda:all(k in bind and close(own[k],fixed[k],1e-8) for k in ('margin','tax','wacc','g','nw')))
 def adopts_operating_inputs():
  return all(k in bind and close(own[k],fixed[k],1e-8) for k in d['operating_policy'])
 if bounds:
  add('assumptions','parameter_domain',2,lambda:allowed)
  add('assumptions','parameter_evidence',3,lambda:proof and adopts_operating_inputs())
 else:
  add('assumptions','forecast_policy',5,lambda:allowed and proof and adopts_operating_inputs())
 add('assumptions','business_quantity',5,lambda:all(flags[k] and close(base[k],refs['base'][k]) for k in M+outputs[len(OUT):]))
 for j,k in enumerate(R):
  add('conditional','revenue'+str(j+1),1,lambda:flags[k] and close(base[k],oracle(d,own)[k]))
 for j,k in enumerate(F):
  def localfc(s):
   w={**own,**cases[s]};obs=avail[s];r=obs[R[j]];e=obs[E[j]];adj=obs[A[j]]
   previous=obs[R[j-1]] if j else w[d['base']]
   taxable=r*w['margin'] if d['n']==7 else e
   ordinary_revenue=r-obs[COL[j]+'16'] if d.get('separate_project_capex') else r
   return e-max(0,taxable)*w['tax']+ordinary_revenue*(w['da']-w['capex'])-(r-previous)*w['nw']+adj
  add('conditional','fcff'+str(j+1),2,lambda:flags[k] and close(base[k],localfc('base')))
 def cond_ev(s):
  w={**own,**cases[s]};cf=[avail[s][k] for k in F]
  return sum(x/(1+w['wacc'])**i for i,x in enumerate(cf[:5],1))+cf[5]/(w['wacc']-w['g'])/(1+w['wacc'])**5
 add('conditional','terminal_and_ev',8,lambda:flags[EV] and close(base[EV],cond_ev('base')))
 add('conditional','equity_bridge',5,lambda:flags[EQ] and close(base[EQ]-base[EV],project(d,own)['bridge']))
 add('conditional','per_share',4,lambda:flags[PX] and close(base[PX],base[EQ]/own['shares'],1e-6))
 for k in F+[EV,EQ,PX]:
  s='margin_test' if k in F else {EV:'capital',EQ:'equitycash',PX:'denominator'}[k]
  add('outcomes',k,1 if k in F else 3,lambda:allowed and close(base[k],refs['base'][k],tol(k)))
 for i,s in enumerate(probe):
  p=divmod(10,len(probe));add('editable',s,p[0]+(i<p[1]),lambda:full(s,outputs))
 add('editable','cost_of_capital',3,lambda:live('capital',EV) and all(close(delta('capital',k),0) for k in outputs if k not in (EV,EQ,PX)) and close(avail['capital'][EV],cond_ev('capital')))
 add('editable','capital_structure',2,lambda:full('equitycash',outputs) and full('denominator',outputs))
 axes={a:sum(c[2] for c in checks.values() if c[0]==a) for a in AX}
 assert [sum(c[1] for c in checks.values() if c[0]==a) for a in AX]==[20,15,35,15,15]
 active=any(flags[k] and numeric(base[k]) and numeric(row[k]) and abs(row[k]-base[k])>tol(k) for row in avail.values() for k in F+[EV,EQ,PX])
 misses={s:[k for k in outputs if s not in avail or not close(avail[s][k],refs[s][k],tol(k))] for s in cases}
 total=sum(axes.values());passed=active and total==100 and all(flags.values()) and not any(misses.values())
 return dict(axes=axes,total=total,reward=int(passed),checks=checks,missing=missing,absolute_misses=misses,observed=avail,expected=refs,bindings=bind,derived=derived,split_bindings=split,manual_review=d.get('manual_review'),cash_layout=cash_layout,parameter_domain=bounds,scenario_status={s:('unexecuted' if s in missing else 'level_mismatch' if misses[s] else 'levels_match') for s in cases},submitted=True)
def empty(reason):
 return dict(axes=dict.fromkeys(AX,0),total=0,reward=0,reason=reason,submitted=False)
def main():
 from zipfile import BadZipFile
 root=Path(__file__).resolve().parent;dst=Path('/logs/verifier');dst.mkdir(exist_ok=True,parents=True)
 try:r=verification('/app/output.xlsx',json.loads((root/'truth.json').read_text()))
 except (FileNotFoundError,BadZipFile) as err:
  if isinstance(err,FileNotFoundError) and Path('/app/output.xlsx').exists():raise
  r=empty('missing or invalid workbook')
 (dst/'scorecard.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str));(dst/'reward.txt').write_text(str(r['reward'])+'\n')
if __name__=='__main__':main()
