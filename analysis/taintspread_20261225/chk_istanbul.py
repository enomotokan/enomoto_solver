import gzip, sys, highspy
import numpy as np
M="/home/user/enomoto_solver/.miplib_cache/istanbul-no-cutoff.mps"; S=sys.argv[1]
v={}
for l in gzip.open(S,"rt"):
    t=l.split()
    if len(t)==2 and t[0]!="=obj=": v[t[0].strip('"')]=float(t[1])
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(M); lp=h.getLp(); n=lp.num_col_
names=[s.strip('"') for s in lp.col_names_]
I=[j for j in range(n) if lp.integrality_[j]!=highspy.HighsVarType.kContinuous]
x=np.array([v.get(names[j],0.) for j in range(n)])
print("列",n,"整数",len(I),"解の列の一致",sum(k in set(names) for k in v),len(v))
print("公開の解の値",float(np.dot(lp.col_cost_,x))+lp.offset_,"整数からのずれの最大",max(abs(x[j]-round(x[j])) for j in I))
for tol in (1e-9,1e-6):
    g=highspy.Highs(); g.setOptionValue("output_flag",False); g.readModel(M)
    g.setOptionValue("primal_feasibility_tolerance",tol); g.setOptionValue("dual_feasibility_tolerance",tol)
    for j in I:
        g.changeColIntegrality(j,highspy.HighsVarType.kContinuous); r=float(round(x[j])); g.changeColBounds(j,r,r)
    g.run(); print("許容",tol,g.modelStatusToString(g.getModelStatus()),repr(g.getInfo().objective_function_value))
