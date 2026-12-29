"""小さい費用 × 広い幅の列。費用を 1e6 倍した同じ問題の解と、元の費用での値を比べる (同じ可能領域)。tinycost.py 始 終"""
import sys,random
from enomoto_solver import Model
def solve(V,R,c):
    M=Model(); X=[M.add_variable(int if i else float,l,u) for l,u,i in V]; M.set_objective(sum(a*x for a,x in zip(c,X)))
    for r,s,b in R:
        e=sum(a*X[j] for j,a in r); M.add_constraint(e<=b if s else e>=b)
    s=M.solve(mip_rel_gap=1e-9,threads=1); return s.status,[x.value for x in X] if s.status=='optimal' else None
bad=0; a,b=map(int,sys.argv[1:3])
for sd in range(a,b):
    g=random.Random(sd); n=g.randint(3,6); V=[]; c=[]
    for j in range(n):
        w=g.choice([1,10,10,1e6,1e8,1e9]); V.append((0.0,float(w),g.random()<.8))
        c.append(float(g.randint(-5,5)) if w<=10 else g.choice([-1,1])*g.choice([1e-10,3e-10,5e-10,9e-10]))
    R=[]
    for _ in range(g.randint(2,5)):
        r=[(j,float(g.choice([-1,1])*g.choice([1,1,1,2,3]))) for j in sorted(g.sample(range(n),g.randint(2,min(4,n))))]
        x=[g.choice([0,V[j][1]//2,V[j][1]]) for j in range(n)]; act=sum(v*x[j] for j,v in r); s=g.random()<.5
        R.append((r,s,act+(1 if s else -1)*g.choice([0,1,5])))
    s1,x1=solve(V,R,c); s2,x2=solve(V,R,[v*1e6 for v in c])
    if s1!=s2: bad+=1; print("BAD",sd,s1,s2); continue
    if x1 is None: continue
    f=lambda x:sum(p*q for p,q in zip(c,x)); d=f(x1)-f(x2)
    if d>1e-5: bad+=1; print("BAD",sd,f(x1),f(x2),'c',c,'x1',x1,'x2',x2)
print('bad',bad)
