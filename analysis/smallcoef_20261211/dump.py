"""種の問題を書き出す (整数列は HiGHS の解の値に固定した LP): python dump.py 種"""
import sys; s=int(sys.argv[1]); sys.argv=['x','0']
import fuzz_smallcoef as F, highspy
lo,up,c,it,rows,rlo,rup=F.gen(s)
h=highspy.Highs(); h.setOptionValue('output_flag',False); K=highspy.kHighsInf
for j in range(len(lo)):
    h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
    if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
for r,l,u in zip(rows,rlo,rup): h.addRow(l if l>-F.inf else -K,u if u<F.inf else K,len(r),[a for a,_ in r],[b for _,b in r])
h.run(); xh=list(h.getSolution().col_value)
for j in range(len(lo)): print(f"x{j} {'int' if it[j] else 'cont'} [{lo[j]}, {up[j]}] c={c[j]!r} hs={xh[j]!r}")
for i,(r,l,u) in enumerate(zip(rows,rlo,rup)):
    print(f"r{i}: {l!r} <= " + " + ".join(f"{a!r}*x{j}" for j,a in r) + f" <= {u!r}   act_hs={sum(a*xh[j] for j,a in r)!r}")
