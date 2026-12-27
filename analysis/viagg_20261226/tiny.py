from enomoto_solver import Model
import highspy, os
I=float("inf")
os.environ["OPENBLAS_NUM_THREADS"]="1"
def hs(v,obj,rows,sm=None):
    h=highspy.Highs(); h.setOptionValue("output_flag",False)
    if sm: h.setOptionValue("small_matrix_value",sm)
    for (t,l,u),c in zip(v,obj):
        h.addVar(l,u); j=h.getNumCol()-1; h.changeColCost(j,c)
        if t is int: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    for r,l,u in rows: h.addRow(l,u,len(r),[j for j,_ in r],[float(a) for _,a in r])
    h.run(); return round(h.getInfo().objective_function_value,6), h.modelStatusToString(h.getModelStatus())
def us(v,obj,rows):
    M=Model(); X=[M.add_variable(t,l,u) for t,l,u in v]; M.set_objective(sum((c*x for c,x in zip(obj,X)),0*X[0]))
    for r,l,u in rows:
        e=sum(a*X[j] for j,a in r)
        if l==u: M.add_constraint(e==l)
        elif l>-I: M.add_constraint(e>=l)
        else: M.add_constraint(e<=u)
    s=M.solve(threads=1); return s.objective, s.status
for T in (int,float):
  for a in (5e-17,1e-13,1e-10,1e-8):
    for U in (1,1e6,1e12):
      for name,rows in [("ax<=0",[([(0,a)],-I,0)]),("ax==0",[([(0,a)],0,0)]),("ax<=aU/2",[([(0,a)],-I,a*U/2)])]:
        print("R",T.__name__,"a=%g U=%g |a|幅=%.0e"%(a,U,a*U),name,"当方",us([(T,0,U)],[-1],rows),"HiGHS",hs([(T,0,U)],[-1],rows))
