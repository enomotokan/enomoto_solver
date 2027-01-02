"""multi.py の照合: python3 fuzzM.py 件数 種 [neg]。選びの組 2〜3 個 (リテラルの向きは乱数)、連続 2 本、並びごとの大 M の行。全部の並びと、連続列の多角形の頂点で式を見る"""
import sys; sys.path.insert(0,'.')
from lib import *
import itertools,random,multi,fam
N=int(sys.argv[1]); random.seed(int(sys.argv[2])); neg='neg' in sys.argv; hit=bad=nr=0
for it in range(N):
    gs=[random.randint(2,3) for _ in range(random.randint(2,3))]; nb=sum(gs); n=nb+2; s=0; S=[]; R=[]
    for g in gs: sg=[random.choice([1,1,-1]) for _ in range(g)]; S.append([(s+i,a) for i,a in enumerate(sg)]); q=sum(a<0 for a in sg); R.append(({j:float(a) for j,a in S[-1]},1.-q,1.-q)); s+=g
    lo=[random.choice([-INF,-3.,0.]),float(random.randint(-2,0))]; hi=[random.choice([INF,8.]),float(random.randint(1,5))]; drp=random.random()<.3
    for t in itertools.product(*S):
        if drp and random.random()<.15: continue
        for _ in range(random.randint(1,2)):
            a=[1.,float(random.randint(-3,3))]; d=float(random.randint(-4,8)); M=float(random.choice([40,60,1000])); c={nb:a[0]}; rh=d
            if a[1]: c[nb+1]=a[1]
            for j,sg in t: c[j]=c.get(j,0.)-M*sg; rh-=M*(1 if sg>0 else 0)
            R.append((c,rh,INF) if random.random()<.5 else ({j:-v for j,v in c.items()},-INF,-rh))
    E=sp.lil_matrix((len(R),n))
    for i,(d,_,_) in enumerate(R):
        for j,v in d.items(): E[i,j]=v
    m=dict(A=E.tocsc(),c=np.ones(n),off=0.,lb=np.r_[np.zeros(nb),lo],ub=np.r_[np.ones(nb),hi],rl=np.array([r[1] for r in R]),ru=np.array([r[2] for r in R]),I=np.arange(n)<nb,cn=[f'c{j}' for j in range(n)],rn=[f'r{i}' for i in range(len(R))])
    G,K,_=multi.detect(m); F,_=multi.rows(m,G,K) if K else ([],0)
    if not F: continue
    hit+=1; nr+=len(F); A,b=fam.mat(F,n); b=b+neg; fail=False
    for p in itertools.product((0.,1.),repeat=nb):
        if not all(sum((p[j] if a>0 else 1-p[j]) for j,a in g)==1 for g in S): continue
        C=[((d.get(nb,0.)*q,d.get(nb+1,0.)*q),(r*q-q*sum(v*p[j] for j,v in d.items() if j<nb))) for d,l,u in R[len(gs):] for q,r in ((1,l),(-1,u)) if abs(r)<1e20]
        V=fam.verts([(a,d) for a,d in C if any(a)],lo,hi,(False,False))
        if V is not None: X=np.hstack([np.tile(p,(len(V),1)),V]); ok=abs(V).max(1)<1e8; fail|=bool(((A@X[ok].T).T<b-1e-5).any())
    bad+=fail; (fail and not neg and bad<4) and print('誤り',it)
print('件数',N,'行が出た',hit,'行',nr,'誤り',bad)
