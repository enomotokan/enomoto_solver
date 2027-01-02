"""選びの組の包の 1 つの式 (SPEC_prod.md) の照合: python3 fuzzU.py 件数 種。有理数で、k と t の端点と中の点を全部見る。
z_k=1 なら w >= a_k t + b_k (行のない k は w >= w0)、t in [L,U]  ⇒  全部の傾き a0 で  w >= a0 t + Σ_k z_k min_t((a_k-a0) t + b_k)。
そろっている k では、a0 = a_k の式が元の条件を含む (元の行を外してよい) ことも見る。"""
import sys,random
from fractions import Fraction as F
random.seed(int(sys.argv[2])); N=int(sys.argv[1]); cut=loose=0
for _ in range(N):
    K=random.randint(2,5); L=F(random.randint(-4,3)); U=L+random.randint(0,6); w0=F(random.randint(-30,0)); R=[(F(random.randint(-4,4)),F(random.randint(-5,5))) if random.random()<.85 else (F(0),w0) for _ in range(K)]
    for k,(a,b) in enumerate(R):
        for s in range(5):
            t=L+(U-L)*F(s,4); w=max(a*t+b,F(-10**6)); best=None
            for a0 in {a for a,_ in R}:
                r=a0*t+min((a-a0)*q+b for q in (L,U)); best=r if best is None else max(best,r); cut+=r>w
            loose+=best<a*t+b
print('件数',N,'切った',cut,'元の条件を言えない',loose)
