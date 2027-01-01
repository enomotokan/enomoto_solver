"""HiGHS の整数の組を固定し、残りの LP を有理数で解いた最適点を 1 行 1 値 (分数) で書く: python3 exactpt.py 種 出力"""
import os, sys, types
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")
sys.path.insert(0, R + "/scripts")
sys.modules.setdefault("enomoto_solver", types.SimpleNamespace(Model=None))
import highspy
from fractions import Fraction as F
import lp_fuzz_wide as w
t = open(R + "/analysis/widecoef_20261224/exact_fix.py").read(); a = t.index("def exact"); b = t.index("if __name__")
exec(t[a:b].replace("return ('opt',float(base-o2[N]))", "y=[F(0)]*k\n    for i,q in enumerate(B):\n        if q<k: y[q]=T[i][N]\n    return ('opt',base-o2[N],[F(round(xi[j])) if isint[j] else F(lo[j])+y[ix[j]] for j in range(n)])"))
def pt(k, strict=False):
    p = w.gen(k, True); g = {}
    o = w.viol; w.viol = lambda p, x, tol: g.update(x=x)
    w.highs(p, strict); w.viol = o
    return p, exact(p, g["x"])
if __name__ == "__main__":
    for s in (False, True):
        p, r = pt(int(sys.argv[1]), s); print(r[0], float(r[1]), len(p[0]), len(p[4]))
    open(sys.argv[2], "w").write("\n".join(map(str, r[2])))
