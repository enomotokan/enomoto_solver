import sys; k=int(sys.argv[1]); nm=sys.argv[2]; sys.path[:0]=['/home/user/enomoto_solver/analysis/widecoef_20261224/exact032','/home/user/enomoto_solver/scripts']; sys.setrecursionlimit(9999)
from fractions import Fraction as F
import lp_fuzz_wide as W,exbb,highspy,json,time
inf=float('inf'); p=W.gen(k,True); lo,up,it,c,rows=p
L=(lo,up,c,it,[r for r,_,_ in rows],[l for _,l,_ in rows],[u for _,_,u in rows]); m=lambda i:max([abs(F(q)) for q in rows[i][1:] if abs(q)<inf]+[F(0)])
ef={'0':lambda i:0,'半ulp':lambda i:m(i)/2**53,'1e-6相対':lambda i:F(1,10**6)*(1+m(i))}[nm]
h=highspy.Highs(); h.setOptionValue('output_flag',False); sd=[]
for tol in (1e-9,1e-6):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('mip_feasibility_tolerance',tol); h.setOptionValue('primal_feasibility_tolerance',tol); h.setOptionValue('mip_rel_gap',1e-9)
    for j in range(len(lo)):
        h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
        if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    for r,l,u in rows: h.addRow(max(l,-highspy.kHighsInf),min(u,highspy.kHighsInf),len(r),[j for j,_ in r],[v for _,v in r])
    h.run()
    if h.getInfo().primal_solution_status==2: sd.append(list(h.getSolution().col_value))
t=time.time(); r=exbb.solve(L,ef,480,sd); print(k,nm,'列',len(lo),'行',len(rows),r[0],None if r[1] is None else float(r[1]),'節',r[3],'%.0fs'%(time.time()-t),flush=True)
