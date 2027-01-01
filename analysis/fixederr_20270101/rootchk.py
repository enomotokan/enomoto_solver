# 根の LP (MPS) の境界・行を正しい点と厳密に比べ、有理数の最適値を出す: rootchk.py mps 点
import sys; from fractions import Fraction as F
sys.path.insert(0,"/home/user/enomoto_solver/analysis/widecoef_20261224"); import highspy, exact
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[1]); L=h.getLp(); x=[F(float(v)) for v in open(sys.argv[2])]
print("列",L.num_col_,"行",L.num_row_)
for j in range(L.num_col_):
    l,u=L.col_lower_[j],L.col_upper_[j]
    d=max(float(F(l)-x[j]),float(x[j]-F(u)))
    print(j,"%.17g %.17g"%(l,u),"点 %.17g"%float(x[j]),"破れ %.2e"%d if d>0 else "")
A=L.a_matrix_; R=[[] for _ in range(L.num_row_)]
for j in range(L.num_col_):
    for k in range(A.start_[j],A.start_[j+1]): R[A.index_[k]].append((j,A.value_[k]))
p=(list(L.col_lower_),list(L.col_upper_),None,list(L.col_cost_),[(sorted(r),l,u) for r,l,u in zip(R,L.row_lower_,L.row_upper_)])
for a in ("off","on"):
    r=exact.check(p,a,1e-9); print("厳密",a,r if isinstance(r,str) else r and r[:2])
for t in (1e-7,1e-9):
    h.setOptionValue("primal_feasibility_tolerance",t); h.clearSolver(); h.run(); print("HiGHS",t,h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value)
