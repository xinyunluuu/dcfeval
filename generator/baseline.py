"""Diagnostic only: number of the nine announced valuation outputs correct before any input edit."""
import json
from pathlib import Path
from summary import rows,ROOT,OLD
def observations():
 out=[]
 for r in rows():
  if r['n']==12:
   p=OLD/'regrades/intel12-contract-v3/reports'/('deepseek.json' if r['model']=='ds' else 'gpt56.json')
   d=json.loads(p.read_text());o=d['observations']['base'];g=d['target'];ks=[x+'12' for x in 'BCDEFG']+['B22','B30','B32']
  else:
   p=ROOT/r['regraded_path'] if r['regraded_path'] else ROOT/r['trial']/'verifier/scorecard.json'
   if not p.exists():o=g={};ks=[]
   else:
    d=json.loads(p.read_text());o=d.get('observed',{}).get('base',{});g=d.get('expected',d.get('gold',{})).get('base',{})
    ks=[x+'5' for x in 'BCDEFG']+['B7','B8','B9'] if g else []
  ok=[k for k in ks if isinstance(o.get(k),(float,int)) and isinstance(g.get(k),(float,int)) and abs(o[k]-g[k])<=(1e-6 if k==ks[-1] else 1e-4)]
  out.append(dict(n=r['n'],model=r['model'],score=r['score'],reward=r['reward'],correct_baseline_outputs=len(ok) if ks else None,matched=ok,missed=[k for k in ks if k not in ok]))
 return out
if __name__=='__main__':(ROOT/'base-nine.json').write_text(json.dumps(observations(),ensure_ascii=False,indent=2)+'\n')
