"""種 N の当方の返した点の行の破れ (絶対・行の右辺に対する相対の最大) と目的値"""
import sys; sys.path.insert(0,'/home/user/enomoto_solver/scripts'); from fractions import Fraction as F
import lp_fuzz_wide as W
for k in map(int,sys.argv[1].split(',')):
    p=W.gen(k,True); lo,up,it,c,rows=p; s,o,x=W.ours(p)
    if not x: print(k,s); continue
    inf=float('inf'); w=(0,)
    x=[F(round(v)) if t else F(v) for v,t in zip(x,it)]
    for i,(r,l,u) in enumerate(rows):
        a=sum(F(v)*x[j] for j,v in r); d=max(F(l)-a if l>-inf else 0,a-F(u) if u<inf else 0); b=max(abs(q) for q in(l,u) if abs(q)<inf)
        if d>w[0]: w=(d,i,b,max(abs(F(v)*x[j]) for j,v in r))
    print('種',k,s,o,'破れ %.3e'%float(w[0]),*( ['行',w[1],'右辺 %.3e'%w[2],'最大の項 %.3e'%float(w[3]),'相対 %.1e'%float(w[0]/w[3])] if w[0] else []))
