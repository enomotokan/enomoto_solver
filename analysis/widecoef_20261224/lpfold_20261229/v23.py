import sys,lpfuzz as f
from fractions import Fraction as F
from enomoto_solver import Model
inf=float('inf'); sd=int(sys.argv[1]); lo,up,c,rows,l,u=f.gen(sd)
m=Model(); x=[m.add_variable(float,a,b) for a,b in zip(lo,up)]; m.set_objective(sum(v*y for v,y in zip(c,x)))
for r,a,b in zip(rows,l,u):
    e=sum(v*x[j] for j,v in r); m.add_constraint(e==a if a==b else (e>=a if a>-inf else e<=b))
m.solve(log=False,threads=1); X=[v.value for v in x]
print('値',sum(a*b for a,b in zip(c,X)),len(lo),len(rows))
for j in range(len(lo)):
    d=max(lo[j]-X[j],X[j]-up[j])
    if d>1e-10: print(' 列',j,'%.2e'%d,lo[j],up[j],X[j])
for i,(r,a,b) in enumerate(zip(rows,l,u)):
    s=sum(F(v)*F(X[j]) for j,v in r); d=max(float(F(a)-s) if a>-inf else 0,float(s-F(b)) if b<inf else 0)
    if d>1e-9: print(' 行',i,'破れ %.2e'%d,(a,b),[(j,v,'固定' if lo[j]==up[j] else '',X[j]) for j,v in r])
