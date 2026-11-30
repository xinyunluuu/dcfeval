"""Only accept one blind instance and log one structurally inactive seed."""
import csv, hashlib, json, random, shutil, warnings
from pathlib import Path
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT.parent/'disney-hulu-evidence/dis-20240928.htm'
SOURCE_HASH='66125a68279229e5e5f14e0bbe2eba058bb01208dc22feaa25c196a39495a857'
# Source, zero-based FY24 SEC HTML table and literal row. Numeric values are extracted at generation.
FIELDS=[
 ('group',71,'Total revenues','FY24 income statement'),('rooms',45,'Available Room Nights (in thousands) (5)','FY24 Domestic hotels'),
 ('occ',45,'Occupancy (4)','FY24 Domestic hotels'),('cash',73,'Cash and cash equivalents','FY24 balance sheet'),
 ('invest',73,'Investments','FY24 balance sheet'),('debt1',73,'Current portion of borrowings','FY24 balance sheet'),
 ('debt2',73,'Borrowings','FY24 balance sheet'),('nci',73,'Noncontrolling interests','FY24 balance sheet'),
 ('shares',75,'Balance at September 28, 2024','FY24 equity statement / Shares')]
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
def facts():
 assert h(SOURCE)==SOURCE_HASH
 with warnings.catch_warnings():
  warnings.simplefilter('ignore',XMLParsedAsHTMLWarning)
  tables=BeautifulSoup(SOURCE.read_bytes(),'lxml').select('table')
 out={}
 for k,i,line,loc in FIELDS:
  rows=[]
  for tr in tables[i].select('tr'):
   cells=[' '.join(c.stripped_strings).replace('\xa0',' ') for c in tr.find_all('td',recursive=False)]
   cells=[c for c in cells if c and c!='$']
   if cells and cells[0]==line:rows.append(cells)
  row,=rows; val=float(row[1].replace(',','').replace('%','').strip())
  out[k]=dict(value=val/100 if k=='occ' else val,source=f'K24 | {loc} | {line}',table=i,row=row)
 return out
def make(seed,F):
 rng=random.Random(seed)
 policy=dict(yield24=300,price=rng.randrange(305,341),other_g=.04,hotel_g=.03,margin=.18,tax=.23,da=.05,capex=.065,nwc=.055,wacc=.09,g=.025)
 hist=[['C17','Domestic','summer','direct',1000,rng.randint(34,39)*10],['C42','Domestic','summer','direct',1000,rng.randint(48,54)*10],
       ['C21','International','summer','direct',1000,595],['C34','Domestic','winter','direct',1000,580],['C59','Domestic','summer','wholesale',1000,665]]
 rng.shuffle(hist)
 lo,hi=sorted(r[5]/r[4] for r in hist if r[1:4]==['Domestic','summer','direct'])
 # Season's lead intensity is a random operating condition, not a seed-specific exception.
 intensity=rng.uniform(.1,.90)
 annual=int(F['rooms']['value']*1000); months=[]
 for i in range(12):
  gross=annual//12+int(i<annual%12)
  closed=round(gross*rng.uniform(.04,.09)) if i==9 else round(gross*rng.uniform(.005,.02))
  cap=gross-closed
  firm=round(cap*(.83 if i==9 else rng.uniform(.67,.75)))
  leads=round(cap*(intensity if i==9 else .25)) if i in (8,9,10) else 0
  months.append(dict(period=f'P{i+1:02}',gross=gross,closed=closed,firm=firm,leads=leads,price=policy['price']))
 return dict(seed=seed,facts=F,policy=policy,history=hist,months=months)
def screen(d):
 eligible=[r for r in d['history'] if r[1:4]==['Domestic','summer','direct']]
 lo,hi=sorted(r[5]/r[4] for r in eligible)
 rows=d['months']; gaps=lambda rate:[m['firm']+rate*m['leads']-(m['gross']-m['closed']) for m in rows]
 low,high=gaps(lo),gaps(hi)
 # Financially material under both legal endpoints even after the small behavioral probes.
 if max(high)<=0:return 'no_capacity_conflict'
 if low[9]<10000 or max(high[8],high[10])>=-10000:return 'weak_or_unstable_intervention'
 assert all(m['firm']<=m['gross']-m['closed'] for m in rows)
 return 'release'
def csvout(path,header,rows):
 with path.open('w',newline='') as f:
  w=csv.writer(f);w.writerow(header);w.writerows(rows)
def produce(start):
 F=facts(); accepted=rejected=None;trace=[]
 for seed in range(start,start+1000):
  d=make(seed,F); status=screen(d);trace.append([seed,status])
  if status=='release' and accepted is None:accepted=d
  if status=='no_capacity_conflict' and rejected is None:rejected=d
  if accepted and rejected:break
 assert accepted and rejected
 dst=ROOT/'agent';dst.mkdir(exist_ok=True)
 shutil.copyfile(SOURCE,dst/'K24.htm')
 shutil.copyfile(ROOT/'rules/task.md',dst/'instruction.md')
 p=accepted['policy']
 csvout(dst/'IC.csv',['id','value'],p.items())
 csvout(dst/'bookings.csv',['period','firm_room_nights','open_eligible_room_night_leads'],[(m['period'],m['firm'],m['leads']) for m in accepted['months']])
 csvout(dst/'engineering.csv',['period','gross_room_nights','closed_room_nights'],[(m['period'],m['gross'],m['closed']) for m in accepted['months']])
 csvout(dst/'cohorts.csv',['cohort','region','season','channel','room_night_leads','converted_room_nights'],accepted['history'])
 save(ROOT/'instance.json',accepted);save(ROOT/'discard.json',dict(reason='no_capacity_conflict',instance=rejected))
 save(ROOT/'selection.json',trace)
