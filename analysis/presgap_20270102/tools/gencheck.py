"""書き換えの総当たりの検査: 小さい問題を乱数で作り、書き換えの前と後で「全部の整数点のうち実行可能なもの」が同じ集合かを見る。python gencheck.py <問題の数> [種]
A: 和 = 1 (か <= 1) の行 → 等式 2 本で入れ替え → 枠の入る側・出る側と整数 f の大 M (doon の型)。B: 1 の数が 0 か 2 の点 (turama の型)。
どちらも係数・符号・含む列を乱数で崩した例と、関係のない行を足した例を混ぜる (手が外れる例でも集合が同じでなければならない)。LP の値が下がらないことも見る"""
import sys,os,itertools; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
K=int(sys.argv[1]); rng=np.random.default_rng(int(sys.argv[2]) if len(sys.argv)>2 else 1); cnt=collections.Counter()
def prob(rows,lb,ub,c):
    n=len(lb); A=np.zeros((len(rows),n))
    for i,(r,_,_) in enumerate(rows):
        for j,v in r.items(): A[i,j]+=v
    return dict(A=sp.csc_matrix(A),c=np.array(c,float),lb=np.array(lb,float),ub=np.array(ub,float),rl=np.array([r[1] for r in rows],float),ru=np.array([r[2] for r in rows],float),I=np.ones(n,bool),cn=[f'x{j}' for j in range(n)],rn=[f'r{i}' for i in range(len(rows))],off=0.)
def feas(m,X): A=(m['A'].toarray()@X.T).T; return ((A>=m['rl']-1e-7)&(A<=m['ru']+1e-7)).all(1)
def genA():
    k=int(rng.integers(3,6)); cutp=int(rng.integers(1,k)); p1,p2=rng.integers(1,4,2); q=int(rng.integers(2,4)); n=k+p1+p2+q; f=n; T=int(rng.integers(3,7)); rows=[]; kk=list(range(k)); P=list(range(k,k+p1+p2)); Q=list(range(k+p1+p2,n)); e=rng.random()<.5
    rows.append(({j:1. for j in kk},1. if e else -INF,1.))
    for N,S in ((kk[:cutp],P[:p1]),(kk[cutp:],P[p1:])):
        s=-1. if rng.random()<.5 else 1.; ineq=rng.random()<.2; r={**{j:s for j in S},**{j:-s for j in N}}; rows.append((r,-INF if ineq and s>0 else 0.,INF if ineq and s<0 else 0.))
    rows.append(({**{j:1. for j in P},**{j:-1. for j in Q}},0.,0.))
    sc=float(rng.choice([1.,1.,2.,-1.]))
    for j in P:
        if rng.random()<.9: a=int(rng.integers(0,T+1)); M=a+int(rng.integers(0,3))*(rng.random()<.5); rows.append(({f:sc,j:-sc*M},sc*(a-M),INF) if sc>0 else ({f:sc,j:-sc*M},-INF,sc*(a-M)))   # f >= a - M(1-x)
    for j in Q:
        if rng.random()<.9: b=int(rng.integers(0,T+1)); M=(T-b)+int(rng.integers(0,3))*(rng.random()<.5); rows.append(({f:1.,j:float(M)},-INF,float(b+M)))   # f <= b + M(1-y)
    for _ in range(int(rng.integers(0,3))): J=rng.choice(n+1,int(rng.integers(2,4)),replace=False); v=rng.integers(-2,3,len(J)); rows.append(({int(j):float(x) for j,x in zip(J,v) if x},-INF,float(rng.integers(0,4))))
    rng.shuffle(rows); return prob(rows,[0]*(n+1),[1]*n+[T],rng.integers(-5,6,n+1))
def genB():
    n=int(rng.integers(3,8)); ex=int(rng.integers(0,3)); col=rng.integers(0,2,n); comp=rng.integers(0,2,n); rows=[({j:1. for j in range(n)},-INF,2.)]; bad=rng.random()<.4
    nc={j:[t for t in range(n) if t!=j and comp[t]==comp[j] and col[t]!=col[j] and rng.random()<.85] for j in range(n)}; ok=lambda a,b: b in nc[a] and a in nc[b]
    for a in range(n):
        for b in range(a):
            if not ok(a,b) and not (bad and rng.random()<.15):
                S=[a,b]
                for c in range(n):
                    if c not in S and all(not ok(c,d) for d in S) and rng.random()<.5: S.append(c)
                if rng.random()<.3: S.append(n+int(rng.integers(0,ex))) if ex else None
                rows.append(({j:1. for j in S},-INF,1.))
    for a in range(n):
        T=[t for t in range(n) if t!=a and (ok(a,t) or rng.random()<.2) and not rng.random()<(.1 if bad else .03)]
        if T: s=float(rng.choice([1.,-1.,2.])); r={a:s,**{t:-s for t in T}}; rows.append((r,-INF,0.) if s>0 else (r,0.,INF))
    for _ in range(int(rng.integers(0,2))): J=rng.choice(n+ex,2,replace=False); rows.append(({int(J[0]):1.,int(J[1]):-1.},-INF,float(rng.integers(0,2))))
    return prob(rows,[0]*(n+ex),[1]*(n+ex),rng.integers(-5,6,n+ex))
def test(nm,m,q,X,F,hit):
    cnt[nm,'試した']+=1
    if not hit: return
    cnt[nm,'当たり']+=1
    if (feas(q,X)!=F).any():
        cnt[nm,'違う']+=1
        if cnt[nm,'違う']<3: print(nm,'違う',m['A'].toarray().tolist(),m['rl'],m['ru'],m['ub'],q['A'].toarray().tolist(),q['rl'],q['ru'],flush=True)
    if F.any():
        a,b=lp(m)[0],lp(q)[0]; cnt[nm,'LP が上がる']+=b>a+1e-6; cnt[nm,'LP が下がる']+=b<a-1e-6
for it in range(K):
    for g,hs in ((genA,'A'),(genB,'B')):
        m=g(); X=np.array(list(itertools.product(*[range(int(u)+1) for u in m['ub']])),float); F=feas(m,X); new=[]; C=cliques(m,new=new); C0=len(C[0]); cnt[hs,'実行可能']+=bool(F.any())
        if hs=='B': q,s=nodes(m,C); test('点の分け',m,q,X,F,s['good']>0); q,s=nodes(m,C,True); test('点の分け (LP を弱めない)',m,q,X,F,s['good']>0)
        sw=swap(m,C); q,_=xfer(m,new+sw); test(hs+' 写し・入れ替え',m,q,X,F,q['A'].shape[0]>m['A'].shape[0])
        if hs=='A':
            q,s=merge(m,C,True); G=merge.G; test('1 本化',m,q,X,F,s['gone']>0); h,t=thresh(m,C,G); test('しきい値',m,h,X,F,t['rows']>0); h,t=thresh(q,C,G); test('1 本化 + しきい値',m,h,X,F,t['rows']>0)
        else: q,s=merge(m,C,False); test('1 本化 (0-1 の和)',m,q,X,F,s['gone']>0)
for k,v in sorted(cnt.items()): print(*k,v)
