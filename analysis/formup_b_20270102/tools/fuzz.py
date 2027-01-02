"""prod.py の積の束ねを小さい乱数の問題の総当たりと照合する: python3 fuzz.py 件数 種。
0-1 の x・選びの行 1〜2 本・w (連続) を乱数で置き、w は下から抑える行だけが許す最小の値に置く (足す行は w の係数が正なので、最小の w で成り立てば全部で成り立つ)。"""
import sys; sys.path.insert(0,'.')
from lib import *
import itertools,random
from prod import detect,rows
N=int(sys.argv[1]); random.seed(int(sys.argv[2])); hit=bad=nr=0
for it in range(N):
    nx=random.randint(1,3); gs=[random.randint(2,4) for _ in range(random.randint(1,2))]; nz=sum(gs); nb=nx+nz; G=[];s=nx
    for g in gs: G.append(list(range(s,s+g))); s+=g
    R=[({j:1. for j in g},1.,1.) for g in G]; nw=0
    if random.random()<.3 and nx>1: R.append(({0:1.,1:-1.},0.,0.))          # 等しい列
    if random.random()<.2 and len(G)>1: R.append(({G[0][0]:1.,G[1][0]:-1.},0.,0.))
    for _ in range(random.randint(1,4)):
        x=random.randrange(nx); g=random.choice(G)
        if random.random()<.5:
            w=nb+nw; nw+=1; a={z:float(random.randint(0,5)) for z in g}; U=max(a.values())+random.choice([0,0,1])
            if U>0: R.append(({w:1.,x:-U,**{z:-v for z,v in a.items() if v}},-U,INF))
        else:
            for z in g:
                if random.random()<.8: w=nb+nw; nw+=1; a=float(random.randint(1,3)); R.append(({w:1.,x:-a,z:-a},-a,INF))
    if random.random()<.3: R.append(({j:float(random.randint(-2,2)) or 1. for j in range(nb)},-INF,float(random.randint(0,4))))
    sgn=[random.choice([1,1,-1]) for _ in R]; n=nb+nw; E=sp.lil_matrix((len(R),n))
    for i,(d,_,_) in enumerate(R):
        for a,b in d.items(): E[i,a]=b*sgn[i]
    m=dict(A=E.tocsc(),c=np.ones(n),lb=np.zeros(n),ub=np.r_[np.ones(nb),np.full(nw,INF)],rl=np.array([l if q>0 else -u for (_,l,u),q in zip(R,sgn)]),ru=np.array([u if q>0 else -l for (_,l,u),q in zip(R,sgn)]),I=np.arange(n)<nb)
    Q=rows(*detect(m)); hit+=bool(Q); nr+=len(Q)
    if not Q: continue
    for p in itertools.product((0.,1.),repeat=nb):
        v=np.r_[p,np.zeros(nw)]; ok=True
        for d,l,u in R:
            ws=[j for j in d if j>=nb]; t=sum(c*v[j] for j,c in d.items() if j<nb)
            if ws: v[ws[0]]=max(v[ws[0]],l-t)
            elif not(l-1e-9<=t<=u+1e-9): ok=False; break
        if ok and any(sum(c*v[j] for j,c in d.items())<b-1e-7 for d,b in Q): bad+=1; print('誤り',it,p); break
print('件数',N,'行が出た',hit,'行',nr,'誤り',bad)
