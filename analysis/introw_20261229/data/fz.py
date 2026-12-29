"""整数の行の fuzz: fz.py 種類 始め 終わり スレッド → 総当たりと違う種を出す。種類 wide (mip_fuzz_wideint)・di (domimpl)・div (大きい公約数)・big (係数 1e9〜1e12、等式・一般の整数)"""
import sys,random,itertools,os,multiprocessing as mp,collections
sys.path.insert(0,'/home/user/enomoto_solver/scripts'); import mip_fuzz_wideint as W
from enomoto_solver import Model
def di(sd):
    g=random.Random(f'di{sd}'); n=g.randint(3,7); M=g.choice([10**8,10**9,3*10**9]); m=g.randint(2,4); R=[]
    w=lambda: g.choice([M,M,M+1,M-1,M+1])
    for _ in range(m):
        S=g.sample(range(n),g.randint(2,n)); r={j:g.choice([1,1,-1])*w() for j in S}; x0=[g.randint(0,1) for _ in range(n)]; R.append((r,None,sum(v*x0[j] for j,v in r.items())+g.choice([0,0,1])))
    return [(0,1)]*n,R,[g.choice([-3,-2,-1,-1,1]) for _ in range(n)]
def big(sd):
    g=random.Random(f'big{sd}'); n,m=g.randint(2,5),g.randint(1,4); M=g.choice([10**9,10**10,10**11,10**12,g.randint(10**9,10**12)]); V=[]
    for _ in range(n): lo=g.choice([0,0,0,1,-3]); V.append((lo,lo+g.choice([1,1,2,4])))
    R=[]
    for _ in range(m):
        x0=[g.randint(*v) for v in V]; S=g.sample(range(n),g.randint(1 if g.random()<.2 else 2,n)); r={j:g.choice([1,-1])*(g.choice([M,M,M+1,M-1,M//2,2*M,2*M+1]) if g.random()<.9 else g.choice([1,2,1000])) for j in S}
        a=sum(v*x0[j] for j,v in r.items()); d=g.choice([0,0,0,1,-1,1,-1,2]); k=g.random(); R.append((r,a+d,a+d) if k<.3 else (r,None,a+d) if k<.65 else (r,a+d,None))
    return V,R,[g.choice([-3,-1,-1,0,1,1,2]) for _ in V]
def div(sd):
    g=random.Random(f'dv{sd}'); n,m=g.randint(2,5),g.randint(1,4); V=[(0,g.choice([1,2,5,9])) for _ in range(n)]; R=[]
    for _ in range(m):
        G=g.choice([10**6,2*10**6,10**7,10**9,g.randint(10**6,10**9)]); x0=[g.randint(*v) for v in V]; S=g.sample(range(n),g.randint(2,n)); r={j:g.choice([1,-1])*G*g.randint(1,4) for j in S}
        a=sum(v*x0[j] for j,v in r.items()); d=g.choice([0,1,-1,-2,2]); k=g.random(); R.append((r,None,a+d) if k<.5 else (r,a+d,None) if k<.9 else (r,a+d,a+d))
    return V,R,[g.choice([-3,-1,-1,0,1,1,2]) for _ in V]
def frac(sd):
    # big の行を 3 か 10 で割る (係数が端数になる行。真の答えは割る前と同じだが、倍精度に丸めるので割った行は厳密ではない)
    V,R,c=big(sd); g=random.Random(f'fr{sd}'); return V,[(r,p,b,g.choice([1,3,10])) for r,p,b in R],c
G=dict(frac=frac,wide=W.gen,di=di,big=big,div=div)
def f(a):
    k,sd,t=a; os.environ['ENOMOTO_MIP_THREADS']=str(t); q=G[k](sd); D=[r[3] if len(r)>3 else 1 for r in q[1]]; q=(q[0],[r[:3] for r in q[1]],q[2]); o=W.best(q)
    V,R,c=q; m=Model(); x=[m.add_variable(int,float(l),float(u)) for l,u in V]
    for (r,p,b),d in zip(R,D):
        if d>1: r={j:v/d for j,v in r.items()}; p=p if p is None else p/d; b=b if b is None else b/d
        e=sum(float(v)*x[j] for j,v in r.items()); m.add_constraint(e==float(p) if p is not None and p==b else e<=float(b) if p is None else e>=float(p))
    m.set_objective(sum(float(p)*y for p,y in zip(c,x))+0.0*x[0]); s=m.solve(mip_rel_gap=0.0,threads=t,time_limit=10.0,log=False)
    if o is None: r='' if s.status=='infeasible' else ('結論なし' if s.status!='optimal' else '良すぎ')
    elif s.status=='optimal': r='良すぎ' if s.objective<o-1e-4 else '悪い' if s.objective>o+1e-4 else ''
    else: r='偽の実行不能' if s.status=='infeasible' else '結論なし'
    return sd,r,s.status,s.objective,o
if __name__=='__main__':
    k,a,b,t=sys.argv[1],*map(int,sys.argv[2:5]); C=collections.Counter(); J=int(sys.argv[5]) if len(sys.argv)>5 else (4 if t==1 else 2)
    with mp.get_context('spawn').Pool(J,maxtasksperchild=500) as P:
        for r in P.imap(f,[(k,s,t) for s in range(a,b)],chunksize=20):
            if r[1]: C[r[1]]+=1; sys.stdout.write(('OUT %s %s %s %s 正 %s %s\n'%(k,r[0],r[2],r[3],r[4],r[1])))
    print('OUT 計',k,a,b,f'{t}T',dict(C))
