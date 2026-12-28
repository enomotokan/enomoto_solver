"""allint.py 種 [緩め]: 整数の組を全部 (少ないときだけ) 固定して有理数の LP を解き、真の最適を出す。根の LP の緩和も有理数と当方の LP で"""
import sys,itertools; s=int(sys.argv[1]); em=sys.argv[2] if len(sys.argv)>2 else '0'; sys.argv=['x']; sys.path.insert(0,'/tmp/claude-0/s/690987479085/scratchpad/bf')
from ewlib import *
lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; p=(lo,up,it,c,list(zip(rows,rl,ru)))
I=[j for j in range(len(c)) if it[j]]; R_=[range(int(lo[j]),int(up[j])+1) for j in I]; n=1
for r in R_: n*=len(r)
print('組',n)
if n<=30000:
    best=[]
    for t in itertools.product(*R_):
        x=list(x0)
        for j,v in zip(I,t): x[j]=float(v)
        v=fix(p,x,F(em))
        if isinstance(v,float): best.append((v,t))
    best.sort(); print('真の最適 (緩め',em,')',best[:4])
q=(lo,up,[False]*len(c),c,p[4]); print('緩和の厳密',fix(q,x0,F(0)))
r=gs['ours']((lo,up,c,[False]*len(c),rows,rl,ru),30.0); print('当方の LP の緩和',r[0],r[1])
