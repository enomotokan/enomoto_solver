import sys; sys.path.insert(0,'/tmp/claude-0/s/336656082733/scratchpad'); import fz
from enomoto_solver import Model
k,sd,t=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); V,R,c=fz.G[k](sd); m=Model(); x=[m.add_variable(int,float(l),float(u)) for l,u in V]
for r,p,b in R:
    e=sum(float(v)*x[j] for j,v in r.items()); m.add_constraint(e==float(p) if p is not None and p==b else e<=float(b) if p is None else e>=float(p))
m.set_objective(sum(float(p)*y for p,y in zip(c,x))+0.0*x[0]); s=m.solve(mip_rel_gap=0.0,threads=t,time_limit=10.0); print(k,sd,s.status,s.objective,'正',fz.W.best((V,R,c)))
try:
    X=[round(v.value) for v in x]; print('点',[v.value for v in x]); print([(sum(v*X[j] for j,v in r.items()),p,b) for r,p,b in R])
except Exception as e: print(repr(e),[a for a in dir(s) if a[0]!='_'])
