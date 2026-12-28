import sys; s=int(sys.argv[1]); sets=[[float(v) for v in a.split(',')] for a in sys.argv[2:]]; sys.argv=['x']; sys.path.insert(0,'/tmp/claude-0/s/690987479085/scratchpad/bf')
from ewlib import *
from fractions import Fraction as Q
lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; I=[j for j in range(len(c)) if it[j]]; p=(lo,up,it,c,list(zip(rows,rl,ru)))
print('n',len(c),'ints',I); print('c',c); print('lo',lo); print('up',up)
for r in p[4]: print(' ',r)
for t in sets:
    x=list(x0)
    for j,v in zip(I,t): x[j]=v
    print(t,'厳密',fix(p,x,F(0)),'緩め1e-6',fix(p,x,F('1e-6')))
    l=list(lo);u=list(up)
    for j,v in zip(I,t): l[j]=u[j]=v
    r=gs['ours']((l,u,c,[False]*len(c),rows,rl,ru),30.0,*([] if True else [])); print('  当方 LP',r)
