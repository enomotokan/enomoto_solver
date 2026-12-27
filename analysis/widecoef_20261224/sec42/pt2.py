import sys,os; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032']; sys.setrecursionlimit(99999)
from fractions import Fraction as F
import exbb
Q='/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read(),Q,'exec'),g)
inf=float('inf'); s=int(sys.argv[1]); p=g['gen'](s,True); lo,up,it,c,R=p; rows=[r for r,a,b in R]; l=[a for r,a,b in R]; u=[b for r,a,b in R]
for k in range(int(sys.argv[2])):
    r=g['ours'](p); print('ANS',k,r[0],r[1],flush=True)
    if r[2] is None: continue
    x=[F(round(v)) if i else F(v) for v,i in zip(r[2],it)]
    w=[]
    for i,q in enumerate(rows):
        a=sum((F(v)*x[j] for j,v in q),F(0)); d=max(F(l[i])-a if l[i]>-inf else F(0), a-F(u[i]) if u[i]<inf else F(0),F(0)); w.append((float(d),i,l[i],u[i]))
    print('ANS   破れ',sorted(w,reverse=True)[:3],flush=True)
    l2=[round(v) if i else a for v,i,a in zip(r[2],it,lo)]; u2=[round(v) if i else a for v,i,a in zip(r[2],it,up)]
    print('ANS   整数',[round(v) for v,i in zip(r[2],it) if i])
    for n,e in (('0',F(0)),('1e-9',F(1,10**9)),('1e-6',F(1,10**6))):
        q=exbb.solve((l2,u2,c,it,rows,l,u),lambda i:e,40,[]); print('ANS   組を固定、緩め',n,q[0],None if q[1] is None else '%.12g'%float(q[1]),flush=True)
