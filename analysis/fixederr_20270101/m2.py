# 当方・HiGHS の整数を固定した厳密値を出す (wit3.py が前半を読み込む)
import sys,re; sys.path[:0]=["scripts"]
import highspy, lp_fuzz_wide as w
src=open("analysis/widecoef_20261224/exact_fix.py").read().split("if __name__")[0]
src=re.split(r"\n(?=seed\b|p *=|k *=|s *=|S *=|import sys;)",src.replace("os.path.dirname(os.path.abspath(__file__))",'"analysis/widecoef_20261224"'))[0]
exec(src[:src.rindex("return")+src[src.rindex("return"):].index("\n")] if False else src)
def hp(p,strict):
    lo,up,it,c,rows=p; h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("mip_rel_gap",0.0); h.setOptionValue("time_limit",20.0)
    if strict:
        h.setOptionValue("presolve","off")
        for o in("primal_feasibility_tolerance","dual_feasibility_tolerance","mip_feasibility_tolerance"): h.setOptionValue(o,1e-9)
    I=highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
        if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    for r,l,u in rows: h.addRow(max(l,-I),min(u,I),len(r),[j for j,_ in r],[v for _,v in r])
    h.run(); return str(h.getModelStatus()),h.getInfo().objective_function_value,list(h.getSolution().col_value)
for k in map(int,sys.argv[1:]):
    p=w.gen(k,True)
    for s in (0,1):
        st,o,x=hp(p,s); print("P",k,"HiGHS 厳" if s else "HiGHS",st.split(".")[-1],o,"整数を固定した厳密値",exact(p,x) if x else None)
