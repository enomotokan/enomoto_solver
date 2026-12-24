"""種 k の答えを MIP の種ごとに厳密に照合: 整数を固定した LP の厳密な最適値 (有理数の単体法) と、返した点の破れ"""
import sys,os,io,contextlib,json; sys.path.insert(0,'/home/user/enomoto_solver/scripts'); sys.path.insert(0,'/home/user/enomoto_solver/analysis/widecoef_20261224')
import lp_fuzz_wide as W
from fractions import Fraction as F
from exact_fix import exact
k=int(sys.argv[1]); FT=1e-6; p=W.gen(k,True); lo,up,it,c,rows=p; st,o,x=W.ours(p)
def viol(x):
    a=[]; 
    for i,(r,l,u) in enumerate(rows):
        s=sum(F(v)*F(x[j]) for j,v in r); d=max(F(l)-s if l>-1e300 else F(0), s-F(u) if u<1e300 else F(0)); a.append((float(d),i,max(abs(v) for _,v in r),l==u))
    return max(a)
xi=[round(v) if it[j] else v for j,v in enumerate(x)]
print(json.dumps(dict(seed=os.environ.get('ENOMOTO_T_MIP_SEED'),st=st,obj=o,viol=viol(x),intgap=max(abs(x[j]-round(x[j])) for j in range(len(x)) if it[j]),ints=[round(x[j]) for j in range(len(x)) if it[j]],exact=str(exact(p,x))[:160])))
