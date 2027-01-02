"""fam.py (まとめ方・検出・出した行) を小さい乱数の問題の総当たりと照合する: python3 fuzzF.py 件数 種 [neg]
0-1 (組 1〜2 個と余り)・整数 1 本・連続 1 本。整数の点を全部並べ、連続 w の区間の両端で、出た全部の行が成り立つかを見る。neg は m_k を 1 だけ大きくした負の対照。"""
import sys; sys.path.insert(0,'.')
from lib import *
import itertools,random,fam
def gen():
    gs=[random.randint(2,4) for _ in range(random.randint(1,2))]; nx=random.randint(0,2); nz=sum(gs); R=[]; s=nx
    for g in gs:
        sg=[random.choice([1,1,1,-1]) for _ in range(g)]; q=sum(a<0 for a in sg); R.append(({s+i:float(a) for i,a in enumerate(sg)},1.-q if random.random()<.7 else -INF,1.-q)); s+=g
    nb=nx+nz; cp=None
    if random.random()<.4: cp=nb; a=random.randrange(nx,nb); t=random.random()<.5; R.append(({cp:1.,a:-1. if t else 1.},0. if t else 1.,0. if t else 1.)); nb+=1
    t,w=nb,nb+1; n=nb+2; L=random.randint(-3,1); U=L+random.randint(0,4); wl=random.choice([-INF,0.,-4.]); wu=random.choice([INF,6.,9.])
    for _ in range(random.randint(1,2)):
        g=random.randrange(len(gs)); z=list(range(nx+sum(gs[:g]),nx+sum(gs[:g+1]))); y=random.choice([[w],[t],[w,t],[w,t]]+([[w,random.randrange(nx)]] if nx else [])); tab=random.random()<.4; base={j:float(random.choice([-2,-1,1,2])) for j in y}
        for k in ([0] if tab else z):
            if random.random()<.15: continue
            d=dict(base)
            if not tab and random.random()<.7: d[y[-1]]=float(random.choice([-3,-2,-1,1,2,3]))
            for j in (z if tab else [k]):
                v=random.randint(-7,7)
                if v: d[cp if cp is not None and j==a and random.random()<.5 else j]=float(v)
            b=float(random.randint(-5,5)); R.append((d,b,INF) if random.random()<.5 else (d,-INF,b))
    E=sp.lil_matrix((len(R),n))
    for i,(d,_,_) in enumerate(R):
        for j,v in d.items(): E[i,j]=v
    m=dict(A=E.tocsc(),c=np.ones(n),off=0.,lb=np.r_[np.zeros(nb),L,wl],ub=np.r_[np.ones(nb),U,wu],rl=np.array([r[1] for r in R]),ru=np.array([r[2] for r in R]),I=np.arange(n)!=w,cn=[f'c{j}' for j in range(n)],rn=[f'r{i}' for i in range(len(R))])
    return m,nb,w,L,U,wl,wu,R
if __name__=='__main__':
    N=int(sys.argv[1]); random.seed(int(sys.argv[2])); neg='neg' in sys.argv; hit=bad=nr=pts=nd=diff=cmpd=0; typ=collections.Counter()
    for it in range(N):
        m,nb,w,L,U,wl,wu,R=gen()
        q,rep=fam.merge(m); z=fam.detect(q); F=z[1]; drop=z[4]
        if not F: continue
        hit+=1; nr+=len(F); M,b=fam.mat(F,len(rep)); b=b+(1. if neg else 0.); A=m['A'].toarray(); aw=A[:,w]; fail=False
        for f in F: typ[f[2]]+=1
        P=np.array([p+(y,0.) for p in itertools.product((0.,1.),repeat=nb) for y in range(L,U+1)]); S=P@A.T; lo=np.full(len(P),wl); hi=np.full(len(P),wu); ok=np.ones(len(P),bool)
        for i in range(len(R)):
            for sg,r in ((1,m['rl'][i]),(-1,-m['ru'][i])):
                if r<=-1e20: continue
                d=r-sg*S[:,i]; c=sg*aw[i]
                if c>0: lo=np.maximum(lo,d/c)
                elif c<0: hi=np.minimum(hi,d/c)
                else: ok&=d<=1e-9
        ok&=lo<=hi+1e-9; lo=np.maximum(lo,-1e6); hi=np.minimum(hi,1e6); P=P[ok]; pts+=len(P)
        for v in (lo[ok],hi[ok]):
            if len(P): X=P.copy(); X[:,w]=v; fail|=bool(((M@X[:,rep].T).T<b-1e-5).any())
        # 置き換えの同値: まとめた後の問題の整数の点と w の格子で、元と置き換えの実行可能性が同じか
        k=len(rep); nw=[j for j in range(k) if q['I'][j]]; cw=[j for j in range(k) if not q['I'][j]]; r2=fam.rep(q,M,b,drop); nd+=len(drop)
        G=[np.arange(q['lb'][j],q['ub'][j]+1) for j in nw]+[np.arange(max(q['lb'][j],-40),min(q['ub'][j],40)+.1,.5) for j in cw]
        if len(cw)<2 and np.prod([len(g) for g in G])<3e5:
            X=np.zeros((int(np.prod([len(g) for g in G])),k)); X[:,nw+cw]=np.stack(np.meshgrid(*G,indexing='ij'),-1).reshape(-1,k)
            ok=[((y:=(h['A']@X.T).T)>=h['rl']-1e-5).all(1)&(y<=h['ru']+1e-5).all(1) for h in (q,r2)]; ne=int((ok[0]!=ok[1]).sum()); diff+=ne>0; cmpd+=1
        if fail: bad+=1;
        if fail and not neg and bad<4: print('誤り',it)
    print('件数',N,'行が出た',hit,'行',nr,dict(typ),'点',pts,'誤り',bad,'| 置き換え: 比べた',cmpd,'外した行',nd,'違い',diff)
