import sys,re
from fractions import Fraction as F
src=open(''+__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/../fuzz_cutinf.py').read().split("\nN, st =")[0]
exec(src)
def solve_h(up,it,c,rows,fix=None,tight=True):
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("mip_rel_gap",0.0)
    if tight:
        for o in ("primal_feasibility_tolerance","dual_feasibility_tolerance","mip_feasibility_tolerance"): h.setOptionValue(o,1e-9)
    for j,u in enumerate(up):
        l=0.0
        if fix is not None and it[j]: l=u=fix[j]
        h.addVar(l,u); h.changeColCost(j,c[j])
        if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    K=highspy.kHighsInf
    for r,l,u in rows: h.addRow(max(l,-K),min(u,K),len(r),[j for j,_ in r],[v for _,v in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, list(h.getSolution().col_value)
def viol(up,it,rows,x):
    x=[F(round(v)) if i else F(v) for v,i in zip(x,it)]
    w=max([F(0)]+[max(-v,v-F(u)) for v,u in zip(x,up)])
    for r,l,u in rows:
        a=sum(F(v)*x[j] for j,v in r)
        if l>-inf: w=max(w,F(l)-a)
        if u<inf: w=max(w,a-F(u))
    return float(w)
for s in map(int,sys.argv[1:]):
    up,it,c,feas,tight=gen(s); rows=tight
    for t in (False,True):
        st,z,x=solve_h(up,it,c,rows,None,t); 
        print(s,"highs tight" if t else "highs",st,z,"viol(rounded)",viol(up,it,rows,x) if x else None, "maxint dev",max(abs(v-round(v)) for v,i in zip(x,it) if i) if x else None)
        if x:
            st2,z2,x2=solve_h(up,it,c,rows,[float(round(v)) for v in x],True); print("   fixed ints:",st2,z2,viol(up,it,rows,x2) if x2 and st2=="Optimal" else None)
