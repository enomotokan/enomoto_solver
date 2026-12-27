"""consc.py 種…: fuzz_smallcoef で、返す点の行の破れ ÷ (1e-6 + 8ε Σ|a x|) の大きい行を出す"""
import sys; SS=list(map(int,sys.argv[1:])); P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; src=open(P).read(); src=src[:src.index('# 調べ終わった種')]; exec(src)
from fractions import Fraction as F
for s in SS:
    lp,x0=gen(s,True); st,z,x=ours(lp,20); lo,up,c,it,rows,l,u=lp
    if x is None: print('SC',s,st,z,'点なし'); continue
    o=[]
    for i,t in enumerate(rows):
        act=sum(F(v)*F(x[j]) for j,v in t); W=F(1,10**6)+8*F(2)**-52*sum(abs(F(v)*F(x[j])) for j,v in t); d=max(F(l[i])-act if l[i]>-inf else F(-1),act-F(u[i]) if u[i]<inf else F(-1)); o.append((float(d/W),float(d),i))
    r=max(o); print('SC',s,st,z,'比 %.2f 破れ %.2e'%r[:2])
    if r[0]>.9: i=r[2]; print('   行',i,rows[i],'両辺',l[i],u[i],'x',[(x[j],it[j],up[j]) for j,_ in rows[i]])
