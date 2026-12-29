# 0-1 列と、係数・費用が M と M±1 の行。総当たりと比べる
import time,sys,random,itertools
from enomoto_solver import Model
bad=0; ex=[]
for sd in range(int(sys.argv[1]),int(sys.argv[2])):
    g=random.Random(f'di{sd}'); n=g.randint(3,7); M=g.choice([10**8,10**9,3*10**9]); m=g.randint(2,4); R=[]
    w=lambda: g.choice([M,M,M+1,M-1,M+1])
    for _ in range(m):
        S=g.sample(range(n),g.randint(2,n)); r={j:g.choice([1,1,-1])*w() for j in S}; x0=[g.randint(0,1) for _ in range(n)]; R.append((r,sum(v*x0[j] for j,v in r.items())+g.choice([0,0,1])))
    c=[g.choice([-3,-2,-1,-1,1]) for _ in range(n)]
    b=min((sum(p*q for p,q in zip(c,x)) for x in itertools.product((0,1),repeat=n) if all(sum(v*x[j] for j,v in r.items())<=u for r,u in R)),default=None)
    md=Model(); X=[md.add_variable(int,0.0,1.0) for _ in range(n)]
    for r,u in R: md.add_constraint(sum(float(v)*X[j] for j,v in r.items())<=float(u))
    md.set_objective(sum(float(p)*q for p,q in zip(c,X))); t0=time.time(); s=md.solve(mip_rel_gap=0.0,threads=1)
    T=time.time()-t0; T>3 and print("OUT SLOW",sd,round(T,1),flush=True)
    ok=(s.status=='infeasible') if b is None else (s.status=='optimal' and abs(s.objective-b)<0.5)
    if not ok:
        bad+=1
        print("OUT",str((sd,R,c,s.status,s.objective,"正解",b))[:420],flush=True)
print('OUT bad',bad); [print('OUT',str(e)[:500]) for e in ex]
