"""widecheck: fuzz_bigbound の種 33291 (gen) の食い違いの再現。python3 repro_bigbound.py [種] [型]  (環境変数で腕を変える)
こちらの状態・目的値・下界と、巨大な境界を無限に戻した問題の HiGHS の値、こちらの解の違反を出す。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
_argv = sys.argv; sys.argv = [_argv[0], "0"]
_o = sys.stdout; sys.stdout = open(os.devnull, "w")
import mip_fuzz_bigbound as fb  # noqa: E402
sys.stdout = _o; sys.argv = _argv
from enomoto_solver import Model  # noqa: E402
s = int(sys.argv[1]) if len(sys.argv) > 1 else 33291
kind = sys.argv[2] if len(sys.argv) > 2 else "gen"
lp, upb = fb.gen(s, kind)
hs, hv = fb.base.highs(lp)
lo, up, c, it, rows, rlo, rup = lp
INF = float("inf")
def solve(ub):
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], ub[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -INF: M.add_constraint(e >= l)
            if u < INF: M.add_constraint(e <= u)
    so = M.solve(mip_rel_gap=1e-9, threads=fb.THREADS, log=bool(os.environ.get("LOG")))
    x = [v.value for v in xs] if so.objective is not None else None
    return so, x
so, x = solve(upb)
v = fb.violation(lp, upb, x) if x else None
print(f"seed {s} {kind} n {len(lo)} m {len(rows)} int {sum(it)} big {sum(1 for u in upb if u == fb.BIG)}; highs {hs} {hv!r}; ours {so.status} {so.objective!r} bound {so.best_bound!r} nodes {so.nodes} viol {v}")
so2, x2 = solve(up)
print(f"  same problem with infinite bounds: ours {so2.status} {so2.objective!r} bound {so2.best_bound!r} nodes {so2.nodes}")
# HiGHS の解の違反と、その整数を固定した LP をこちらで解いた値 (厳密に実行可能な点で HiGHS の値が出るか)
if os.environ.get("HCHK"):
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -INF else -K, up[j] if up[j] < INF else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -INF else -K, u if u < INF else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); hx = list(h.getSolution().col_value)
    print("  highs x", [round(v, 9) for v in hx], "viol", fb.violation(lp, up, hx), "obj", sum(cc * v for cc, v in zip(c, hx)))
    print("  ours  x", [round(v, 9) for v in x])
    fl = [round(hx[j]) if it[j] else lo[j] for j in range(len(lo))]; fu = [round(hx[j]) if it[j] else up[j] for j in range(len(lo))]
    M = Model(); xs = [M.add_variable(float, fl[j], fu[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * xx for cc, xx in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -INF: M.add_constraint(e >= l)
            if u < INF: M.add_constraint(e <= u)
    so3 = M.solve(log=False)
    print("  LP with HiGHS's integers fixed (ours):", so3.status, so3.objective)
