"""種の問題で、整数列を比べ先 (HiGHS) の解の値に固定した LP を当方で解き、HiGHS の目的値と比べる: PYTHONPATH=/root/hs116 python lpfix.py 種"""
import sys; s=int(sys.argv[1]); sys.argv=['x','0']
import fuzz_smallcoef as F, highspy
from enomoto_solver import Model
lp=F.gen(s); lo,up,c,it,rows,rlo,rup=lp
h=highspy.Highs(); h.setOptionValue('output_flag',False); K=highspy.kHighsInf
for j in range(len(lo)):
    h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
    if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
for r,l,u in zip(rows,rlo,rup): h.addRow(l if l>-F.inf else -K,u if u<F.inf else K,len(r),[a for a,_ in r],[b for _,b in r])
h.run(); xh=list(h.getSolution().col_value); print("HiGHS", h.getInfo().objective_function_value, xh)
M=Model(); xs=[M.add_variable(float, round(xh[j]) if it[j] else lo[j], round(xh[j]) if it[j] else up[j]) for j in range(len(lo))]
M.set_objective(sum(cc*x for cc,x in zip(c,xs)))
for r,l,u in zip(rows,rlo,rup):
    e=sum(v*xs[j] for j,v in r)
    if l==u: M.add_constraint(e==l)
    else:
        if l>-F.inf: M.add_constraint(e>=l)
        if u<F.inf: M.add_constraint(e<=u)
so=M.solve(); x=[v.value for v in xs]; print("ours LP", so.status, so.objective, x)
