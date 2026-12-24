"""MIP の種について、当方の点の行の破れを当方の許容 (1e-6 + 1e-9 |右辺|) に対する比で出す: tolchk.py 種,種,.. (WIDE_EQ・ENOMOTO_MIP_THREADS は環境変数)"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
import lp_fuzz_wide as W
for s in map(int,sys.argv[1].split(',')):
    p=W.gen(s,True); st,o,x=W.ours(p); lo,up,it,c,rows=p
    if not x: print("@@",s,st); continue
    w=(0,0,0,0)
    for r,l,u in rows:
        a=sum(v*x[j] for j,v in r); d=max(l-a,a-u); b=l if l-a>a-u else u
        w=max(w,(d,d/(1e-6+1e-9*abs(b)),d/max(1,max(abs(v) for _,v in r)),b))
    print("@@",s,st,o,"破れ 絶対 %.2e / 当方の許容 %.2f / 最大係数比 %.2e 右辺 %.3e"%w)
