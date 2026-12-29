# 同じ種を N 回: rep.py 種 スレッド 回数
import sys,collections; sys.path.insert(0,'/home/user/enomoto_solver/scripts'); sd,t,N=map(int,sys.argv[1:4]); sys.argv=['x']
import mip_fuzz_wideint as W
from enomoto_solver import Model
V,R,c=W.gen(sd); C=collections.Counter()
for _ in range(N):
    m=Model(); x=[m.add_variable(int,float(l),float(u)) for l,u in V]
    for r,p,q in R:
        e=sum(float(v)*x[j] for j,v in r.items()); m.add_constraint(e==float(p) if p is not None and p==q else e<=float(q) if p is None else e>=float(p))
    m.set_objective(sum(float(p)*y for p,y in zip(c,x))+0.0*x[0]); s=m.solve(mip_rel_gap=0.0,threads=t,time_limit=5.0,log=False); C[s.status,s.objective]+=1
print(dict(C),'正',W.best((V,R,c)))
