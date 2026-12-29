import sys,itertools
R='/home/user/enomoto_solver/'; sys.path[:0]=[R+'analysis/widecoef_20261224/exact032',R+'analysis/widecoef_20261224/lpfold_20261229']; import exbb,lpfuzz as lf,highspy
from fractions import Fraction as F
Q=R+'scripts/lp_fuzz_wide.py'; sys.argv=[Q,'1','9310770']; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0],Q,'exec'),g)
lo,up,it,c,R_=g['gen'](9310770,True); rows=[r[0] for r in R_]; l=[r[1] for r in R_]; u=[r[2] for r in R_]
from enomoto_solver import Model
m=Model(); x=[m.add_variable(int if i else float,a,b) for a,b,i in zip(lo,up,it)]; m.set_objective(sum(v*y for v,y in zip(c,x)))
for r,a,b in zip(rows,l,u):
    e=sum(v*x[j] for j,v in r)
    if a==b: m.add_constraint(e==a)
    else:
        if a>-1e300: m.add_constraint(e>=a)
        if b<1e300: m.add_constraint(e<=b)
s=m.solve(log=False,threads=1,mip_rel_gap=1e-9); print('ours',s.status,s.objective)
X=g["ours"](g["gen"](9310770,True))[2]; print("X",X)
for tol in (1e-6,1e-9):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('primal_feasibility_tolerance',tol); h.setOptionValue('mip_feasibility_tolerance',tol); h.setOptionValue('mip_rel_gap',1e-9); h.setOptionValue('time_limit',60.0)
    for a,b,v,i in zip(lo,up,c,it):
        h.addVar(a,b); k=h.getNumCol()-1; h.changeColCost(k,v)
        if i: h.changeColIntegrality(k,highspy.HighsVarType.kInteger)
    for r,a,b in zip(rows,l,u): h.addRow(max(a,-1e30),min(b,1e30),len(r),[j for j,_ in r],[v for _,v in r])
    h.run(); print('HiGHS',tol,h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value)
    sol=list(h.getSolution().col_value)
    for nm,p in (('HiGHS の整数',sol),('ours の整数',X)):
        L2,U2=list(lo),list(up)
        for j in range(len(lo)):
            if it[j]: L2[j]=U2[j]=float(round(p[j]))
        for e in (0,1e-9,1e-6): print('  ',nm,'固定、緩め',e,lf.exact((L2,U2,c,rows,l,u),e)[1])
