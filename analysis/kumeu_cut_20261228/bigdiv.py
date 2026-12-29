import sys,random,itertools
from enomoto_solver import Model
bad={}; tot=0; ex=[]
for sd in range(int(sys.argv[1]),int(sys.argv[2])):
    g=random.Random(f'gn{sd}'); n=g.randint(2,4); G=g.choice([10**5,2*10**6,10**7,10**8,3*10**8]); m=g.randint(1,3)
    V=[(0,g.choice([1,1,2,5])) for _ in range(n)]; x0=[g.randint(*v) for v in V]; R=[]
    for _ in range(m):
        S=g.sample(range(n),g.randint(2,n)); r={j:G*g.choice([1,1,-1,2,3,-2]) for j in S}; a=sum(v*x0[j] for j,v in r.items())
        k=g.choice([0,1,2]); d=g.choice([-1,-2,1,0]); 
        if k==0: R.append((r,None,a+G+d))
        elif k==1: R.append((r,a-G+d,None))
        else: R.append((r,None,a+g.choice([0,1])))
    c=[g.choice([-3,-1,1,2,-2]) for _ in V]; b=None
    for x in itertools.product(*[range(l,u+1) for l,u in V]):
        if all((l is None or sum(v*x[j] for j,v in r.items())>=l) and (u is None or sum(v*x[j] for j,v in r.items())<=u) for r,l,u in R):
            z=sum(p*q for p,q in zip(c,x)); b=z if b is None else min(b,z)
    M=Model(); X=[M.add_variable(int,float(l),float(u)) for l,u in V]
    for r,l,u in R:
        e=sum(float(v)*X[j] for j,v in r.items()); M.add_constraint(e<=float(u) if l is None else e>=float(l))
    M.set_objective(sum(float(p)*q for p,q in zip(c,X))+0.0*X[0]); s=M.solve(mip_rel_gap=0.0,threads=int(sys.argv[3]) if len(sys.argv)>3 else 1); tot+=1
    if s.status!='optimal' or abs(s.objective-b)>1e-4:
        k=(G,s.status); bad[k]=bad.get(k,0)+1
        if len(ex)<3: ex.append((sd,V,R,c,s.status,s.objective,'正解',b))
print('OUT',tot,bad); [print('OUT',e) for e in ex]
