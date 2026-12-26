"""種ごとに、当方・HiGHS (許容 1e-9 と 1e-6)・厳密な最適の値と、行の破れの最大 (有理数で計る。整数は丸めてから) を並べる: hv.py 種,..  """
import sys,os; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032','/home/user/enomoto_solver/scripts']; sys.setrecursionlimit(9999)
from fractions import Fraction as F
import lp_fuzz_wide as W,exbb,highspy
inf=float('inf')
for k in map(int,sys.argv[1].split(',')):
    p=W.gen(k,True); lo,up,it,c,rows=p
    def viol(x):
        x=[F(round(v)) if i else F(v) for v,i in zip(x,it)]; b=(F(0),None)
        for i,(r,l,u) in enumerate(rows):
            a=sum(F(v)*x[j] for j,v in r)
            for d in ((F(l)-a) if abs(l)<inf else F(0),(a-F(u)) if abs(u)<inf else F(0)):
                if d>b[0]: b=(d,i)
        return "値 %.10g 破れ %.2e (行 %s)"%(float(sum(F(a)*b for a,b in zip(c,x))),float(b[0]),b[1])
    L=(lo,up,c,it,[r for r,_,_ in rows],[l for _,l,_ in rows],[u for _,_,u in rows]); sd=[]; print("種",k)
    st,ob,x=W.ours(p); print("  当方      ",st,viol(x)); 
    for t in (1e-9,1e-6):
        h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('mip_feasibility_tolerance',t); h.setOptionValue('primal_feasibility_tolerance',t); h.setOptionValue('mip_rel_gap',1e-9); h.setOptionValue('threads',1)
        for j in range(len(lo)):
            h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
            if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
        for r,l,u in rows: h.addRow(l if l>-inf else -highspy.kHighsInf,u if u<inf else highspy.kHighsInf,len(r),[j for j,_ in r],[v for _,v in r])
        h.run(); z=list(h.getSolution().col_value); sd.append(z); print("  HiGHS %.0e"%t,str(h.getModelStatus()).split('.')[-1],viol(z))
    for e in (0,F(1,10**9),F(1,10**8),F(1,10**7),F(1,10**6)):
        r=exbb.solve(L,lambda i:e,60,sd); print("  厳密 緩め %.0e: %s %s"%(float(e),r[0],None if r[1] is None else "%.10g"%float(r[1])),"" if r[2] is None else "整数 "+str([int(v) for v,i in zip(r[2],it) if i]))
