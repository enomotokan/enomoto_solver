"""contract.py 種: 返す点の整数の組を固定し、行を 0 / 1e-6 / 契約の幅 (1e-6 + 8ε Σ|a x|、MipProblem::is_feasible と同じ) 緩めた厳密な最適と、返す値・行の破れと幅の比を並べる"""
import sys; s=int(sys.argv[1]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
p=g['gen'](s,True); lo,up,it,c,R=p; r=g['ours'](p); x=next((v for v in r[2:] if hasattr(v,'__len__')),None)
if x is None: print('CON',s,r[:2],'点なし'); sys.exit()
rows=[a for a,_,_ in R]; W=[F(1,10**6)+8*F(2)**-52*sum(abs(F(v)*F(x[j])) for j,v in t) for t in rows]
V=[max(F(a)-sum(F(v)*F(x[j]) for j,v in t) if a>-inf else F(-1),sum(F(v)*F(x[j]) for j,v in t)-F(b) if b<inf else F(-1)) for t,a,b in R]
l2=[round(v) if i else a for v,i,a in zip(x,it,lo)]; u2=[round(v) if i else a for v,i,a in zip(x,it,up)]; o=[]
for e in (lambda i:F(0),lambda i:F(1,10**6),lambda i:W[i]):
    q=exbb.solve((l2,u2,c,it,rows,[a for _,a,_ in R],[b for _,_,b in R]),e,40,[]); o.append(q[1] and float(q[1]))
k=max(range(len(R)),key=lambda i:V[i]/W[i]); print('CON',s,r[:2],'同じ組の厳密 0/1e-6/契約幅',o,'破れ %.1e 幅 %.1e 比 %.2f'%(float(V[k]),float(W[k]),float(V[k]/W[k])))
