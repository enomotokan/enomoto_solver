"""種 76: 当方の点の整数の組を固めた LP の、行の許容を絶対値でどこまで締められるか (有理数の LP でなく HiGHS で行の破れの最大を最小化)。HiGHS の点とも比べる"""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import lp_fuzz_wide as w, highspy
p = w.gen(76, True); lo, up, it, c, rows = p
def hpt(strict):
    global X
    q=w.viol
    w.viol=lambda p,x,tol:(globals().__setitem__('X',x),q(p,x,tol))[1]
    r=w.highs(p,strict); w.viol=q; print('HiGHS',strict,r)
def minviol(ints):
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    for o in ("primal_feasibility_tolerance", "dual_feasibility_tolerance"): h.setOptionValue(o, 1e-10)
    n = len(lo); C = [j for j in range(n) if not it[j]]
    for j in C: h.addVar(lo[j], up[j])
    h.addVar(0, highspy.kHighsInf); t = len(C); h.changeColCost(t, 1.0); pos = {j: i for i, j in enumerate(C)}
    for r, l, u in rows:  # 右辺から整数の分を厳密に引く。破れは 1e-6 単位の変数 t
        k = sum(v * ints[j] for j, v in r if it[j]); cc = [(pos[j], v) for j, v in r if not it[j]]
        if l > -1e300: h.addRow(l - k, highspy.kHighsInf, len(cc) + 1, [a for a, _ in cc] + [t], [b for _, b in cc] + [1e-3])
        if u < 1e300: h.addRow(-highspy.kHighsInf, u - k, len(cc) + 1, [a for a, _ in cc] + [t], [b for _, b in cc] + [-1e-3])
    h.run(); return h.getModelStatus(), h.getInfo().objective_function_value * 1e-3
for l in (False,True):
    hpt(l)
    import highspy as hs; x=X; st=o="HiGHS"; print("当方", st, o); I = {j: round(x[j]) for j in range(len(lo)) if it[j]}; print("整数", list(I.values())); print("連続列", sum(not i for i in it), "整数を固めた時の行の破れの最小", minviol(I))
print("行 16", rows[16])
