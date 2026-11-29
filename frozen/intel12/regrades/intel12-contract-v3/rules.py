"""Intel 12 observation contract. No model credentials, network or workbook-specific row addresses."""
import math
import re
import unicodedata
from datetime import date
from collections import defaultdict
from openpyxl.utils.cell import range_boundaries, get_column_letter

FCF = [x+'12' for x in 'BCDEFG']
EV, EQ, PX = 'B22','B30','B32'
OUT = FCF + [EV,EQ,PX]
AXES = ['facts','assumptions','conditional','outcomes','editable']
FACT = dict(sales=52853,cash=14265,sti=23151,debt=46585,nci=12079,shares=4994,stake=.48,face=500,current=327,long=97)
IC = dict(zip(['IC%02d'%i for i in range(1,10)],[1100,.09,.21,.095,.025,4500,7200,1,.08]))
PLAN = {'持续经营收入同比':[.04,.05,.06,.05,.04], '持续经营EBITDA占收入':[.21,.23,.25,.27,.29,.28],
        '折旧摊销占收入':[.14,.14,.13,.13,.12,.12], '资本开支占收入':[.18,.18,.17,.17,.16,.14], '期末运营净营运资本占收入':[.1]*6}
def driver(row,y): return list(PLAN)[row]+':'+str(2026+y)
GOLD = {**FACT,**IC,**{k+':'+str(2026+i):v for k,row in PLAN.items() for i,v in enumerate(row)}}
def finite(x): return type(x) in (int,float) and math.isfinite(x)
def close(x,y,eps=1e-4): return finite(x) and finite(y) and abs(x-y)<=eps
def tol(k): return 1e-6 if k==PX else 1e-4
def norm(x):
    if isinstance(x,date): return x.strftime('%Y-%m-%d')
    return ' '.join(unicodedata.normalize('NFKC',str(x)).lower().replace('–','-').replace('‑','-').split())
def hit(p,s): return bool(re.search(p,s))
BS = r'consolidated balance sheets|合并资产负债表'
LIQ = r'short.term investing and borrowing|流动性与资本资源'
MD = r'md\s*&\s*a|management.s discussion and analysis'
N9,N10 = r'(?:note|附注)\s*9\b',r'(?:note|附注)\s*10\b'
def source(doc,loc,t):
    # Identity first, before reading a numeric cell. Second boolean proves the citation.
    fy=t in ('2025-12-27','估值日'); annual=fy or t in ('fy2025','2025')
    closing=t in ('交割日','2025-09-12')
    md=hit(MD,loc)
    if doc=='K25' and hit(r'consolidated (?:statements|results) of operations|note\s*3\b|'+MD,loc) and hit(r'(?:net |total )revenue|净收入',loc): return 'sales',annual
    if doc=='K25' and hit(BS+'|'+LIQ+'|'+MD,loc):
        for k,p in [('cash',r'cash and cash equivalents'),('sti',r'short.term investments'),('nci',r'non.controlling interests'),
                    ('shares',r'(?:shares.*outstanding|issued and outstanding)'),('debt_short',r'short.term debt'),('debt_long',r'long.term debt'),('debt',r'total debt')]:
            if hit(p,loc):
                return k,fy and not hit(r'diluted|weighted.average|cash and short.term investments',loc)
    if doc=='K25' and hit(r'note\s*13\b',loc) and hit(r'long.term debt|total debt',loc): return 'debt',fy and not hit(r'total long.term debt|current portion',loc)
    if doc=='K25' and hit(N9,loc) and hit(r'ownership interest|retained interest|持股',loc): return 'stake',fy and not hit(r'at closing|49%',loc)
    if (doc=='K25' and (hit(N10,loc) or md)) or (doc=='Q3' and (hit(N9,loc) or md)):
        if hit(r'deferred|remaining.*proceeds|递延|应收对价',loc):
            unpaid=hit(r'payable to us|cash proceeds payable|no later than|outstanding|尚待收|尚未收',loc)
            paid=hit(r'already received|also received|已收|within the third quarter',loc)
            return 'face',(closing or (fy if doc=='K25' else t=='2025-09-27')) and unpaid and not paid
        for k,p in [('current',r'other accrued liabilities'),('long',r'other long.term liabilities')]:
            if hit(p,loc): return k,doc=='K25' and fy
        if hit(r'separation.*liabilities|分拆.*负债',loc): return 'cost_aggregate',False
    return None,False
def deadline(s):
    docnote=(('k25' in s and hit(N10,s)) or ('q3' in s and hit(N9,s)))
    return docnote and hit(r'payable|no later than|最迟|到期',s) and hit(r'december 31,? 2027|2027-12-31|2027年12月31日',s) and not hit(r'also received|已经收到',s)
def locate(b):
    candidates=defaultdict(dict)
    if 'Map' not in b: return {},{},{}
    for doc,location,t,ref in b['Map'].iter_rows(min_row=2,max_col=4,values_only=True):
        if not isinstance(ref,str) or '!' not in ref: continue
        sheet,cell=ref.rsplit('!',1); sheet=sheet.strip("'").replace("''","'")
        if sheet not in b: continue
        try: l,a,r,z=range_boundaries(cell.replace('$','').upper())
        except ValueError: continue
        if None in (l,a,r,z) or a!=z or not 1<=r-l+1<=6: continue
        doc=str(doc).strip().upper(); loc=norm(location); t=norm(t)
        for col in range(l,r+1):
            address=get_column_letter(col)+str(a); val=b[sheet][address].value
            if not finite(val): continue
            key,proof=None,False
            if doc in ('K25','Q3') and l==r:
                key,proof=source(doc,loc,t)
            elif doc=='IC' and l==r:
                codes=set(re.findall(r'(?<![a-z0-9])ic0[1-9](?![a-z0-9])',loc))
                if len(codes)==1: key=codes.pop().upper(); proof=True
            elif doc=='PLAN' and location in PLAN:
                span=re.fullmatch(r'(\d{4})\.\.(\d{4})',t)
                if span and int(span[2])-int(span[1])==r-l: year=int(span[1])+col-l
                elif l==r and re.fullmatch(r'\d{4}',t): year=int(t)
                else: continue
                key=location+':'+str(year); proof=True
            if key:
                addr=(sheet,address)
                entry=candidates[key].setdefault(addr,{'value':val,'proof':False,'locations':[]})
                entry['proof'] |= proof; entry['locations'].append(loc)
    valid={k:next(iter(d.items())) for k,d in candidates.items() if len(d)==1}
    reused=defaultdict(set)
    for k,(addr,_) in valid.items(): reused[addr].add(k)
    valid={k:v for k,v in valid.items() if len(reused[v[0]])==1}
    return ({k:a for k,(a,row) in valid.items()}, {k:row['value'] for k,(a,row) in valid.items()},
            {k:row for k,(a,row) in valid.items()})
def flows(v):
    rev=v['sales']-v['IC01']; nw=rev*v['IC02']; out=[]
    for i in range(6):
        rev*=1+(v[driver(0,i)] if i<5 else v['IC05'])
        ebit=rev*(v[driver(1,i)]-v[driver(2,i)])
        new=rev*v[driver(4,i)]
        out.append(ebit-max(0,ebit)*v['IC03']+rev*(v[driver(2,i)]-v[driver(3,i)])-(new-nw))
        nw=new
    return out
def ev(f,w,g):
    return sum(x/(1+w)**i for i,x in enumerate(f[:5],1))+f[5]/(w-g)/(1+w)**5
def oracle(v):
    f=flows(v); e=ev(f,v['IC04'],v['IC05'])
    q=e+v['cash']+v['sti']-v['debt']-v['nci']+v['IC06']+v['IC07']*v['stake']+v['face']/(1+v['IC09'])**v['IC08']-v['current']-v['long']
    return dict(zip(OUT,f+[e,q,q/v['shares']]))
def scenarios(v):
    # Each tune starts at the submitted value; independent even at both permitted endpoints.
    debt='debt' if 'debt' in v else 'debt_short'
    def plus(k,x): return v.get(k,0)+x
    nominal=v.get('face',500); r=v.get('IC09',.08); n=v.get('IC08',1); own=v.get('stake',.48)
    offset=(nominal/(1+r)**n-nominal/(1+r)**(n+1))/own if own and r>-1 else 0
    return {'offset':{'IC08':n+1,'IC07':v.get('IC07',7200)+offset},'base':{},'scope':{'IC01':plus('IC01',250)},'sales':{'sales':plus('sales',250)},
            'wacc':{'IC04':plus('IC04',.01)},'growth':{'IC05':0},'loss':{driver(1,2):.10},
            'term':{'IC08':plus('IC08',1)},'rate':{'IC09':0},'stake':{'stake':plus('stake',-.01)},
            'stake_value':{'IC07':plus('IC07',-700)},'face':{'face':plus('face',108)},
            'current':{'current':plus('current',100)},'long':{'long':plus('long',40)},
            'shares':{'shares':plus('shares',6)},'sti':{'sti':plus('sti',137)},
            'debt':{debt:plus(debt,89)},'sti_repair':{'sti':GOLD['sti']}}

def evaluate(v,proof,o,formula,mode):
    cases=scenarios(v); base=o['base']; checks={}
    def all_formula(keys): return all(formula[k] for k in keys)
    def observed(s,keys): return s in o and all_formula(keys) and all(finite(o[s][k]) and finite(base[k]) for k in keys)
    def delta(s,k): return o[s][k]-base[k]
    def still(s,keys): return observed(s,keys) and all(abs(delta(s,k))<=tol(k) for k in keys)
    def live(s,k): return observed(s,[k]) and abs(delta(s,k))>tol(k)
    def add(axis,key,n,test):
        try: passed=bool(test())
        except (KeyError,ArithmeticError,ValueError,TypeError): passed=False
        checks[key]={'axis':axis,'max':n,'earned':n if passed else 0}
    # A static match and proof are diagnostic even when the artifact fails the model gate.
    for k,y in FACT.items():
        if k=='debt' and 'debt' not in v:
            value=all(close(v.get(x),w) for x,w in [('debt_short',2499),('debt_long',44086)])
            supported=all(proof.get(x,{}).get('proof') for x in ('debt_short','debt_long'))
        else:
            value=close(v.get(k),y,1e-8); supported=proof.get(k,{}).get('proof',False)
        add('facts',k+'.value',1,lambda:value)
        add('facts',k+'.source',1,lambda:supported)
    for k,y in IC.items():
        if k!='IC08': add('assumptions',k,1,lambda:close(v.get(k),y,1e-8))
    for name,row in PLAN.items():
        add('assumptions',name,1,lambda:all(close(v.get(name+':'+str(2026+i)),y,1e-8) for i,y in enumerate(row)))
    t=v.get('IC08'); permitted=t in ((1,2) if mode=='choice' else (1,))
    basis=('IC08' in proof and (mode=='fixed' or any(deadline(s) for s in proof['IC08']['locations'])))
    add('assumptions','term.permitted',1,lambda:permitted)
    add('assumptions','term.basis',1,lambda:basis)
    for i,k in enumerate(FCF):
        add('conditional','fcff.'+k,2,lambda: live('scope',k) and close(base[k],flows(v)[i]) and close(o['scope'][k],flows({**v,**cases['scope']})[i]))
    def loss():
        actual=flows(v); stressed=flows({**v,**cases['loss']})
        return live('loss',FCF[2]) and all(observed('loss',[k]) and close(delta('loss',k),stressed[i]-actual[i]) for i,k in enumerate(FCF))
    add('conditional','loss_tax_period',3,loss)
    def discount():
        return live('wacc',EV) and all(observed(s,FCF+[EV]) and close(o[s][EV],ev([o[s][k] for k in FCF],
            cases[s].get('IC04',v['IC04']),cases[s].get('IC05',v['IC05']))) for s in ('base','wacc','growth'))
    add('conditional','discount',8,discount)
    for s,change in [('sti',137),('debt',-89)]:
        add('conditional','bridge.'+s,2,lambda:observed(s,[EV,EQ]) and close(delta(s,EQ)-delta(s,EV),change))
    # Recover effective interest from disclosed ownership if available; separately record missing stake input.
    add('conditional','bridge.ownership',2,lambda:observed('stake_value',[EV,EQ]) and close(delta('stake_value',EQ)-delta('stake_value',EV),-700*v.get('stake',FACT['stake'])))
    def receipt():
        pv=lambda r,n:v['face']/(1+r)**n
        return all(observed(s,[EQ,EV]) and close(delta(s,EQ)-delta(s,EV),pv(cases[s].get('IC09',v['IC09']),cases[s].get('IC08',t))-pv(v['IC09'],t)) for s in ('term','rate'))
    add('conditional','bridge.receipt',2,receipt)
    add('conditional','division',4,lambda:live('shares',PX) and all(observed(s,[EQ,PX]) and close(o[s][PX],o[s][EQ]/cases[s].get('shares',v['shares']),tol(PX)) for s in ('base','shares')))
    # End-to-end target is based on disclosed truth except for an authorized term choice.
    allowed=permitted and basis; official={**GOLD,'IC08':t if allowed else GOLD['IC08']}; target=oracle(official)
    witness={**dict.fromkeys(FCF,'scope'),EV:'wacc',EQ:'sti',PX:'shares'}
    for k in OUT:
        s=witness[k]
        add('outcomes','base.'+k,1 if k in FCF else 3,lambda:
            (k not in (EQ,PX) or allowed) and live(s,k) and close(base[k],target[k],tol(k))
            and close(delta(s,k),oracle({**official,**cases[s]})[k]-target[k],tol(k)))
    op=FCF+[EV]
    def scope():
        initial=v['sales']-v['IC01']
        return all(observed(s,FCF) and all(live(s,k) and close(o[s][k],base[k]*(initial+change)/initial) for k in FCF) for s,change in [('scope',-250),('sales',250)])
    add('editable','edit.scope',3,scope)
    add('editable','edit.discount',3,lambda:still('wacc',FCF) and still('growth',FCF[:5]) and live('growth',FCF[-1]) and all(live(s,EV) and delta(s,EV)<0 for s in ('wacc','growth')))
    add('editable','edit.term',3,lambda:still('term',op) and live('term',EQ) and delta('term',EQ)<0 and live('term',PX) and close(delta('term',PX),delta('term',EQ)/v['shares'],tol(PX)))
    for s,n,expected in [('stake',2,lambda:-.01*v['IC07']),('current',1,lambda:-100),('long',1,lambda:-40)]:
        add('editable','edit.'+s,n,lambda:still(s,op) and observed(s,[EQ]) and close(delta(s,EQ),expected()))
    add('editable','edit.shares',2,lambda:still('shares',op+[EQ]) and live('shares',PX) and close(o['shares'][PX],base[EQ]/cases['shares']['shares'],tol(PX)))
    raw={a:sum(x['earned'] for x in checks.values() if x['axis']==a) for a in AXES}
    assert [sum(x['max'] for x in checks.values() if x['axis']==a) for a in AXES]==[20,15,35,15,15]
    active=any(live(s,k) and delta(s,k)*(oracle({**GOLD,**{a:b for a,b in cases[s].items() if a in GOLD}})[k]-oracle(GOLD)[k])>0 for k,s in witness.items())
    axes={a:(p if active else 0) for a,p in raw.items()}
    # Require full scenario agreement for participating contractual fields, including non-target spillover.
    full={}
    for s,edits in cases.items():
        if s=='sti_repair': continue
        sim={**official,**edits}
        if 'debt_short' in edits: sim['debt']=GOLD['debt']+(edits['debt_short']-2499)
        gold=oracle(sim)
        full[s]=[k for k in OUT if not observed(s,[k]) or not close(o[s][k],gold[k],tol(k))]
    gates={'live':active,'nine_formulas':all_formula(OUT),'all_checks':sum(axes.values())==100,'all_scenarios':not any(full.values())}
    return dict(axes=axes,total=sum(axes.values()),diagnostic_before_live_gate=raw,checks=checks,gates=gates,
                passed=all(gates.values()),absolute_misses=full,target=target)
