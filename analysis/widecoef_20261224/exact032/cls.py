import sys; K=list(map(int,sys.argv[1:])); sys.argv=['x']; sys.path.insert(0,'/home/user/enomoto_solver/analysis/widecoef_20261224/exact032')
from fractions import Fraction as F
import random,highspy,exbb,json
P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; src=open(P).read(); src=src[src.index('def gen('):src.index('def ours(')]
inf=float('inf'); exec(src)
for k in K:
    L,x0=gen(k,True); lo,up,c,it,rows,l,u=L; h=highs(L,True); sd=[x0]+([h[2]] if h[2] is not None else [])
    m=lambda i:max([abs(F(q)) for q in (l[i],u[i]) if abs(q)<inf]+[F(0)])
    lev={'0':lambda i:0,'半ulp':lambda i:m(i)/2**53,'1e-9':lambda i:F(1,10**9),'1e-6':lambda i:F(1,10**6),'1e-9相対':lambda i:F(1,10**9)*(1+m(i)),'1e-6相対':lambda i:F(1,10**6)*(1+m(i))}
    out={'種':k,'HiGHS':h[1],'x0':float(sum(F(a)*F(b) for a,b in zip(c,x0)))}
    for nm,ef in lev.items():
        r=exbb.solve(L,ef,60,sd); out[nm]=[r[0],None if r[1] is None else float(r[1]),r[3]]
    print(json.dumps(out,ensure_ascii=False),flush=True)
