"""conscan.py 始め 終わり: 返す点が契約の幅 (1e-6 + 8ε Σ|a x|、有理数で計算) を越えて行を破る種を出す"""
import sys; A,B=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
n=0
for s in range(A,B):
    p=g['gen'](s,True); lo,up,it,c,R=p; r=g['ours'](p); x=next((v for v in r[2:] if hasattr(v,'__len__')),None)
    if x is None: continue
    n+=1; w=0
    for t,a,b in R:
        act=sum(F(v)*F(x[j]) for j,v in t); W=F(1,10**6)+8*F(2)**-52*sum(abs(F(v)*F(x[j])) for j,v in t)
        d=max(F(a)-act if a>-inf else 0,act-F(b) if b<inf else 0); w=max(w,float(d/W))
    if w>1: print('BADPT',s,r[:2],'比 %.2f'%w)
print('SCAN',A,B,'点',n)
