"""Describe observed failure evidence without changing the grader or declaring missing Map fields incorrect."""
import json
from pathlib import Path
from summary import rows,ROOT,OLD
def find(r):
 t=Path(r['trial'])
 if not t.is_absolute():t=ROOT/t
 if r['n']==12:
  return {'stage':'historical','evidence':'DeepSeek 经营预算跨年引用；用其 FCFF 复算，EV 多 1,484.08。' if r['model']=='ds' else '短期投资 484 对 23,151；只修输入，九个输出恢复。'}
 if r['error'] and not r['submitted']:return {'stage':'execution','evidence':r['error']+'；没有可用工作簿。'}
 if not r['submitted']:return {'stage':'delivery','evidence':'试次结束未采集到 /app/output.xlsx。'}
 p=ROOT/r['regraded_path'] if r.get('regraded_path') else t/'verifier/scorecard.json'
 if not p.exists():return {'stage':'infra','evidence':'缺少评分器回执'}
 c=json.loads(p.read_text());a=c.get('observed',{});g=c.get('expected',c.get('gold',{}));bx=a.get('base',{});by=g.get('base',{})
 if r['reward']==1:return {'stage':'passed','evidence':'基准与全部隐藏干预通过'}
 missing=c.get('missing',{})
 if not bx:return {'stage':'interface','evidence':c.get('reason','无基准观测')}
 business=list('BCDEFG');fields=[('经营量',x+'15') for x in business]+[('收入',x+'12') for x in business]+[('EBIT',x+'13') for x in business]+[('专项现金调整',x+'14') for x in business]+[('FCFF',x+'5') for x in business]+[('EV','B7'),('普通股价值','B8'),('每股','B9')]
 if r['n']==5:fields=[('间夜',x+'12') for x in 'BCDEFGHIJKLM']+[('收入',x+'14') for x in business]+[('FCFF',x+'5') for x in business]+fields[-3:]
 failures=[]
 for stage,k in fields:
  actual,ref=bx.get(k),by.get(k)
  if ref is None:continue
  if not isinstance(actual,(float,int)) or abs(actual-ref)>(1e-6 if k=='B9' else 1e-4):failures.append(dict(stage=stage,cell='Out!'+k,actual=actual,expected=ref))
 return {'stage':failures[0]['stage'] if failures else ('定位与证据' if missing else '隐藏干预或分项证据'),
         'first_observable':failures[:1],'other_affected_cells':[x['cell'] for x in failures[1:]],
         'unaddressable_probes':missing,'failed_items':r['lost'],'base_price':bx.get('B9'),'expected_base_price':by.get('B9')}
def main():
 out=[dict(n=r['n'],model=r['model'],**find(r)) for r in rows()]
 (ROOT/'failure-evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');return out
if __name__=='__main__':main()
