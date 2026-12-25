"""「最適」と返した点の行の破れを有理数で数える (HiGHS とは比べない)。python3 cnt.py 数 始め → 種 状態 値 絶対の破れの最大 Σ|ax|比 秒"""
import sys,time
from fractions import Fraction as F
sys.path.insert(0,"/home/user/enomoto_solver/scripts")
import lp_fuzz_wide as w
N,A=int(sys.argv[1]),int(sys.argv[2])
for s in range(A,A+N):
    p=w.gen(s,True); t=time.time(); st,ob,x=w.ours(p); t=time.time()-t; v=rel=0.0
    if x:
        y=[F(round(a)) if i else F(a) for a,i in zip(x,p[2])]
        for r,l,u in p[4]:
            a=sum(F(c)*y[j] for j,c in r); mg=float(sum(abs(F(c)*y[j]) for j,c in r))
            d=max(float(F(l)-a) if l>-1e300 else 0.0, float(a-F(u)) if u<1e300 else 0.0)
            if d>v: v,rel=d,d/mg if mg else 0
    print("C",s,st,ob,"%.3g"%v,"%.3g"%rel,"%.2f"%t,flush=True)
