"""種の問題で、HiGHS の解と当方の解 (整数を HiGHS の値に固定した LP) の行ごとの絶対の破れを並べる: python rowviol.py 種"""
import sys, os; s=int(sys.argv[1]); sys.argv=['x','0']
import fuzz_smallcoef as F, highspy
from enomoto_solver import Model
lo,up,c,it,rows,rlo,rup=F.gen(s)
h=highspy.Highs(); h.setOptionValue('output_flag',False); K=highspy.kHighsInf
for j in range(len(lo)):
    h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
    if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
for r,l,u in zip(rows,rlo,rup): h.addRow(l if l>-F.inf else -K,u if u<F.inf else K,len(r),[a for a,_ in r],[b for _,b in r])
h.run(); xh=list(h.getSolution().col_value)
M=Model(); xs=[M.add_variable(float, round(xh[j]) if it[j] else lo[j], round(xh[j]) if it[j] else up[j]) for j in range(len(lo))]
M.set_objective(sum(cc*x for cc,x in zip(c,xs)))
for r,l,u in zip(rows,rlo,rup):
    e=sum(v*xs[j] for j,v in r)
    if l==u: M.add_constraint(e==l)
    else:
        if l>-F.inf: M.add_constraint(e>=l)
        if u<F.inf: M.add_constraint(e<=u)
M.solve(); xo=[v.value for v in xs]
obj=lambda x: sum(a*b for a,b in zip(c,x))
print(f"obj hs {obj(xh)!r} ours {obj(xo)!r}")
for i,(r,l,u) in enumerate(zip(rows,rlo,rup)):
    def v(x):
        a=sum(q*x[j] for j,q in r); return max((l-a) if l>-F.inf else 0, (a-u) if u<F.inf else 0, 0.0)
    print(f"r{i} {'eq' if l==u else 'in'} viol hs {v(xh):.3e} ours {v(xo):.3e}")
