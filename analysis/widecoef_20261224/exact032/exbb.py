"""小さい MIP を有理数だけで解く分枝限定 (証明つき)。LP は有理数の 2 段の単体法 (上下限は列の置き換え、Bland)。
solve(lo,up,c,it,rows,l,u,ef): 行 i の右辺を ef(i) (有理数) だけ緩める。返り値 (最適値 F | None = 実行不能 | '上限', 点, 節の数)"""
from fractions import Fraction as F
import time
inf=float('inf')
def lp(lo,up,c,A,b):
    """min c x, A x <= b, lo <= x <= up (有限)。返り値 (値, x) か None"""
    n=len(lo); fr=[j for j in range(n) if lo[j]<up[j]]; k=len(fr)
    rows=[]; 
    for r,h in zip(A,b):
        rhs=h-sum((v*lo[j] for j,v in r.items()),F(0)); row=[r.get(j,F(0)) for j in fr]
        if all(v==0 for v in row):
            if rhs<0: return None
            continue
        s=max(abs(v) for v in row); rows.append([v/s for v in row]+[rhs/s])
    for i,j in enumerate(fr):
        row=[F(0)]*k; row[i]=F(1); rows.append(row+[up[j]-lo[j]])
    m=len(rows); base=sum((F(c[j])*lo[j] for j in range(n)),F(0))
    if k==0: return base,list(lo)
    # 列: 0..k-1 の y、k = 人工変数、右辺。基底の列は持たない (小さい表)
    T=[r[:k]+[F(-1)]+[r[k]] for r in rows]; N=list(range(k))+[-1]; B=[k+i for i in range(m)]
    o1=[F(0)]*k+[F(1)]+[F(0)]; o2=[F(c[j]) for j in fr]+[F(0),F(0)]
    def piv(i,j):
        p=T[i][j]; Ti=T[i]; q=[v/p for v in Ti]; q[j]=1/p
        for R in T+[o1,o2]:
            if R is Ti: continue
            f=R[j]
            if f!=0:
                for t in range(len(R)):
                    if t!=j: R[t]-=f*q[t]
                R[j]=-f/p
        T[i]=q; B[i],N[j]=N[j],B[i]
    def run(o,ban):
        while True:
            C=[t for t in range(k+1) if N[t]!=ban and o[t]<0]
            if not C: return
            j=min(C,key=lambda t:N[t]); i=min((i for i in range(m) if T[i][j]>0),key=lambda i:(T[i][-1]/T[i][j],B[i]),default=None)
            assert i is not None
            piv(i,j)
    i=min(range(m),key=lambda i:T[i][-1])
    if T[i][-1]<0:
        piv(i,k); run(o1,None)
        if -o1[-1]>0: return None
        if -1 in B:
            i=B.index(-1); j=next((t for t in range(k+1) if T[i][t]!=0),None); assert j is not None; piv(i,j)
    run(o2,-1)
    y=[F(0)]*k
    for i,q in enumerate(B):
        if 0<=q<k: y[q]=T[i][-1]
    x=list(lo)
    for i,j in enumerate(fr): x[j]=lo[j]+y[i]
    return base-o2[-1],x
def solve(L,ef,tl=60,seed=()):
    lo,up,c,it,rows,l,u=L; n=len(lo); A=[];b=[]
    for i,(r,a,h) in enumerate(zip(rows,l,u)):
        d={}
        for j,v in r: d[j]=d.get(j,F(0))+F(v)
        e=F(ef(i))
        if h<inf: A.append(d); b.append(F(h)+e)
        if a>-inf: A.append({j:-v for j,v in d.items()}); b.append(-(F(a)-e))
    c=[F(v) for v in c]; best=None; bx=None; t0=time.time(); nodes=0; st=[([F(v) for v in lo],[F(v) for v in up])]
    # 始めの点 (整数の組) で上界を作る
    for z in seed:
        a=list(st[0][0]); h=list(st[0][1])
        for j in range(n):
            if it[j]: a[j]=h[j]=F(round(z[j]))
        r=lp(a,h,c,A,b)
        if r and (best is None or r[0]<best): best,bx=r
    while st:
        if time.time()-t0>tl: return ('上限',best,min(lp(a,h,c,A,b)[0] if lp(a,h,c,A,b) else F(10**30) for a,h in st) if len(st)<60 else None,nodes)
        a,h=st.pop(); nodes+=1; r=lp(a,h,c,A,b)
        if r is None or (best is not None and r[0]>=best): continue
        z,x=r; fr=[(abs(x[j]-round(x[j])),j) for j in range(n) if it[j] and x[j].denominator!=1]
        if not fr: best,bx=z,x; continue
        _,j=max(fr); f=x[j].__floor__(); h1=list(h); h1[j]=F(f); a2=list(a); a2[j]=F(f+1)
        P=[(a2,h),(a,h1)] if x[j]-f<F(1,2) else [(a,h1),(a2,h)]
        st+=P
    if bx is not None:
        assert all(lo[j]<=bx[j]<=up[j] and (not it[j] or bx[j].denominator==1) for j in range(n)) and all(sum((v*bx[j] for j,v in d.items()),F(0))<=q for d,q in zip(A,b))
    return ('証明',best,bx,nodes)
