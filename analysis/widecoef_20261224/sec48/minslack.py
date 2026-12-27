"""minslack.py 種 回数: 返す点の整数の組ごとに、全部の行を一律に緩めて初めて実行可能になる緩めの最小 (二分、有理数で判定) と、そのときの値"""
import sys; s,N=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
p=g['gen'](s,True); lo,up,it,c,R=p; rows=[a for a,_,_ in R]; seen={}
for _ in range(N):
    r=g['ours'](p); x=next((v for v in r[2:] if hasattr(v,'__len__')),None); k=tuple(round(v) for v,i in zip(x,it) if i); seen.setdefault(k,[r[1],0])[1]+=1
    if k not in [q for q in seen if len(seen[q])>2]: seen[k][2:]=[x]
def f(x,e):
    l2=[round(v) if i else a for v,i,a in zip(x,it,lo)]; u2=[round(v) if i else a for v,i,a in zip(x,it,up)]
    q=exbb.solve((l2,u2,c,it,rows,[a for _,a,_ in R],[b for _,_,b in R]),lambda i:e,40,[]); return q[1]
for k,(z,n,x) in sorted(seen.items(),key=lambda t:t[1][0]):
    a,b=F(0),F(1,10**6)
    if f(x,a) is not None: print('MS',s,z,n,'回 緩めなしで可'); continue
    for _ in range(30):
        m=(a+b)/2
        if f(x,m) is None: a=m
        else: b=m
    print('MS',s,z,n,'回 最小の緩め %.3e'%float(b))
for t in (False,True): print('MS HiGHS',g['highs'](p,t))
