"""ourex.py 種: 当方の返す整数の組を固定し、有理数で厳密な最適を解く (行を 0・1e-9 緩めたとき)"""
import sys; s=int(sys.argv[1]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
from fractions import Fraction as F
p=g['gen'](s,True); lo,up,it,c,R=p; r=g['ours'](p); x=next((v for v in r[2:] if hasattr(v,'__len__')),None); rows=[a for a,_,_ in R]
if x:
    l2=[round(v) if i else a for v,i,a in zip(x,it,lo)]; u2=[round(v) if i else a for v,i,a in zip(x,it,up)]; o=[]
    for e in (F(0),F(1,10**9),F(1,10**6)):
        q=exbb.solve((l2,u2,c,it,rows,[a for _,a,_ in R],[b for _,_,b in R]),lambda i:e,40,[]); o.append(q[1] and float(q[1]))
    w=max(max(a-sum(v*x[j] for j,v in t),sum(v*x[j] for j,v in t)-b) for t,a,b in R); print('OUREX',s,r[:2],'厳密 / 1e-9 / 1e-6 緩め',o,'行の破れ %.1e'%w,[round(x[j]) for j in range(len(x)) if it[j]])
else: print('OUREX',s,r[:2])
