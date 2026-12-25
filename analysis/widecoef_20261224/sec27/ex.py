"""広い係数の MIP の種を有理数の分枝限定で解く: 行の緩めを 0・絶対 1e-6・許容の決まり (1e-6+1e-9|b|)・相対 1e-6 にしたときの厳密な最適。python3 ex.py 種 [秒]"""
import sys; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032','/home/user/enomoto_solver/scripts']; sys.setrecursionlimit(9999)
from fractions import Fraction as F
import lp_fuzz_wide as W,exbb,highspy
inf=float('inf'); k=int(sys.argv[1]); T=float(sys.argv[2]) if len(sys.argv)>2 else 60; p=W.gen(k,True); lo,up,it,c,rows=p
L=(lo,up,c,it,[r for r,_,_ in rows],[l for _,l,_ in rows],[u for _,_,u in rows]); m=lambda i:max([abs(F(q)) for q in rows[i][1:] if abs(q)<inf]+[F(0)])
sd=[]
for tol in (1e-9,1e-6):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('mip_feasibility_tolerance',tol); h.setOptionValue('primal_feasibility_tolerance',tol); h.setOptionValue('mip_rel_gap',1e-9); h.setOptionValue('threads',1); h.setOptionValue('time_limit',20.0)
    for j in range(len(lo)):
        h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
        if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    for r,l,u in rows: h.addRow(l if l>-inf else -highspy.kHighsInf,u if u<inf else highspy.kHighsInf,len(r),[j for j,_ in r],[v for _,v in r])
    h.run()
    if h.getModelStatus()==highspy.HighsModelStatus.kOptimal: sd.append(list(h.getSolution().col_value))
if len(sys.argv)>3:
    r=exbb.solve(L,lambda i:0,T,sd); x=None
    if r[0]=='証明': x=r[2]
    else:
        # 上限で終わったら、HiGHS の点の整数の組を固定して厳密に解く
        for z in sd:
            L2=([float(round(z[j])) if it[j] else lo[j] for j in range(len(lo))],[float(round(z[j])) if it[j] else up[j] for j in range(len(lo))])+L[2:]
            q=exbb.solve(L2,lambda i:0,T,[z])
            if q[1] is not None and (x is None or q[1]<bv): bv,x=q[1],q[2]
    print(",".join(repr(float(v)) for v in x)); sys.exit()
o=[]
for nm,ef in {'0':lambda i:0,'半ulp':lambda i:m(i)/2**53,'絶対1e-6':lambda i:F(1,10**6),'許容':lambda i:F(1,10**6)+F(1,10**9)*m(i),'相対1e-6':lambda i:F(1,10**6)*(1+m(i))}.items():
    r=exbb.solve(L,ef,T,sd); o.append(f"{nm}: {r[0]} {None if r[1] is None else '%.10g'%float(r[1])}")
print("種",k," | ".join(o),flush=True)
