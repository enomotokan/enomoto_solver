"""行の束の式 (rowblk.solve) を小さい乱数の問題の全部の整数点と照合する: python3 fuzzB.py 件数 種。π は乱数 (LP の双対でなくてよいことの確かめ)、費用の桁は 1 か 1e7、整数だけの列と連続の列を混ぜる。
連続の列は、整数の点ごとに g の最小を LP で出して比べる。"""
import sys; sys.path.insert(0,'.')
from lib import *
import random,itertools
import rowblk as r
N=int(sys.argv[1]); random.seed(int(sys.argv[2])); made=bad=noint=0
for it in range(N):
    n=random.randint(3,6); M=random.randint(3,6); A=np.array([[random.choice([0,0,1,-1,2,-3,5]) for _ in range(n)] for _ in range(M)],float); I=np.array([random.random()<.7 for _ in range(n)]); ub=np.array([float(random.randint(1,2)) for _ in range(n)]); sc=random.choice([1.,1e7])
    pt=np.array([random.randint(0,int(u)) for u in ub],float); ax=A@pt; rl=np.where(np.random.default_rng(it).random(M)<.6,ax-random.randint(0,2),-INF); ru=np.where(rl==-INF,ax+random.randint(0,2),INF); c=sc*np.array([random.randint(-5,5) for _ in range(n)],float)
    R=sorted(random.sample(range(M),random.randint(1,M-1))); K=sorted(set(np.flatnonzero(abs(A[R]).sum(0)).tolist()))
    if not K: continue
    r.G.update(A=sp.csc_matrix(A),c=c,lb=np.zeros(n),ub=ub,rl=rl,ru=ru,I=I,pi=sc*np.array([random.uniform(-2,2) for _ in range(M)]),x=np.zeros(n)); K,g,b,_,_=r.solve((R,K))
    if not I[K].any(): noint+=1
    if b<-1e20: continue
    made+=1; J=np.flatnonzero(I); C=np.flatnonzero(~I); G=np.zeros(n); G[K]=g; best=INF
    for p in itertools.product(*[range(int(ub[j])+1) for j in J]):
        p=np.array(p,float); s=A[:,J]@p
        if not len(C):
            if (s>=rl-1e-9).all() and (s<=ru+1e-9).all(): best=min(best,G[J]@p)
            continue
        from scipy.optimize import linprog
        fl=rl>-INF; Q=np.vstack([-A[fl][:,C],A[~fl][:,C]]); q=np.r_[s[fl]-rl[fl],ru[~fl]-s[~fl]]; o=linprog(G[C],A_ub=Q,b_ub=q,bounds=[(0,u) for u in ub[C]])
        if o.status==0: best=min(best,G[J]@p+o.fun)
    if b>best+1e-5*max(1.,abs(g).max(initial=0)): bad+=1; print('誤り',it,b,best)
print('件数',N,'式が出た',made,'整数列なしの束',noint,'誤り',bad)
