"""Independent business identities used to qualify the ten instance families before publication."""
from grader import value,oracle,F,R,E,A,M,EV,EQ,PX,close
def check(d):
 v=value(d)
 obs=lambda **change:oracle(d,{**v,**change})
 base=obs();n=d['n']
 def flat(result,cells):return all(close(result[c],base[c]) for c in cells)
 def diff(result,cells):return any(not close(result[c],base[c]) for c in cells)
 assert v['wacc']>v['g'] and all(abs(base[c])>1e-4 for c in F)
 if n==1:
  x=obs(post=v['post']+120);assert close(x[R[0]]-base[R[0]],120*(v['acq_g']-v['core']))
 if n==2:
  x=obs(late=v['late']+.1);assert flat(x,R+E) and close(x[F[0]]-base[F[0]],-.1*v['bill']) and close(x[F[1]]-base[F[1]],.1*v['bill'])
 if n==3:
  x=obs(lease=v['lease']+100);assert flat(x,R+F+[EV]) and close(x[EQ]-base[EQ],-100)
  assert diff(obs(start=v['start']+1),M+F)
 if n==4:
  x=obs(limit=.07);y=obs(limit=.07,hair=.95);assert close(x[M[0]],y[M[0]]) and diff(obs(hair=.85),R)
 if n==6:
  x=obs(choice=2);assert flat(x,M) and x[R[0]]<base[R[0]]
 if n==7:
  x=obs(amort=v['amort']+.18);assert flat(x,F) and diff(x,E)
  x=obs(paid=v['paid']-.15);assert flat(x,E) and diff(x,F)
 if n==8:
  x=obs(shift=v['shift']+.28);assert flat(x,F+[EV]) and x[EQ]<base[EQ]
  assert obs(stop=9)[EQ]<base[EQ]
 if n==9:
  x=obs(transfer=.2);assert flat(x,R+F+[EV,EQ,PX]) and diff(x,M)
  assert obs(fxprice=.18)[R[0]]>base[R[0]]
 if n==10:
  assert flat(obs(fund=.9),R+F+[EV,EQ,PX]) and diff(obs(cert=4),M)
 if n==11:
  x=obs(payyear=2);assert flat(x,E+M) and diff(x,F)
  x=obs(exitmonth=9);assert flat(x,A) and diff(x,E)
 if d['choice']:assert diff(obs(choice=2),[PX])
 return True
