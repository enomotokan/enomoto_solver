import json,sys,highspy; from fractions import Fraction as F
d=json.load(open(sys.argv[1])); n=len(d["c"]); I=highspy.kHighsInf
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("presolve","off")
for o in("primal_feasibility_tolerance","dual_feasibility_tolerance"): h.setOptionValue(o,1e-10)
for j in range(n): h.addVar(-I if d["lb"][j] is None else d["lb"][j], I if d["ub"][j] is None else d["ub"][j]); h.changeColCost(j,d["c"][j])
for r,b in zip(d["rows"],d["b"]): h.addRow(b,b,len(r),[t[0] for t in r],[t[1] for t in r])
h.run(); print(h.getInfo().objective_function_value, h.modelStatusToString(h.getModelStatus())); s=h.getSolution()
nk=len(d["orig"])
for j in range(n):
    v=s.col_value[j]; print("x%d"%d["orig"][j] if j<nk else "s%d"%(j-nk),"費用",d["c"][j],[d["lb"][j],d["ub"][j]],"値",v,"双対",s.col_dual[j],"移動",d["shift"][j] if j<nk else "")
for i,(r,b) in enumerate(zip(d["rows"],d["b"])): print(i,b,r)
