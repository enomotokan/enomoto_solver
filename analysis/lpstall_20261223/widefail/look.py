import sys; sys.path.insert(0,'scripts'); import lp_fuzz_wide as W
from enomoto_solver import Model
import random
def shrink(p,pred):
    lo,up,it,c,rows=p
    ch=True
    while ch:
        ch=False
        for i in range(len(rows)-1,-1,-1):
            q=(lo,up,it,c,rows[:i]+rows[i+1:])
            if q[4] and pred(q): rows=q[4]; ch=True
    used={j for r,_,_ in rows for j,_ in r}
    return lo,up,it,c,rows,used
inf_=lambda p:W.ours(p)[0]=='infeasible'
for sd in map(int,sys.argv[1:]):
    p=W.gen(sd,False); assert inf_(p)
    lo,up,it,c,rows,used=shrink(p,inf_)
    print('SEED',sd,'縮めた後の行',len(rows))
    for r,l,u in rows: print('ROW',l,u,r)
    print('BND',{j:up[j] for j in sorted(used)})
