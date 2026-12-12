"""fuzz_smallcoef の食い違いの切り分け: python triage.py 種 ...
生成元の点 x0 と HiGHS の解の実行可能性 (feasible、許容 1e-6 相対)、それぞれの目的値、当方の状態と値を出す"""
import sys, random, importlib
sys.argv, args = [sys.argv[0], "0"], sys.argv[1:]
import fuzz_smallcoef as F  # noqa: E402  (問題数 0 で読み込む)
import highspy
inf = float("inf")
for s in map(int, args):
    lp = F.gen(s); lo, up, c, it, rows, rlo, rup = lp
    g = random.Random(s)  # x0 を作り直す (gen と同じ乱数の並び)
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); hx = list(h.getSolution().col_value) if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else None
    os_, ov, ox = F.ours(lp)
    def obj(x): return sum(ci * xi for ci, xi in zip(c, x))
    def maxviol(x):
        v = 0.0
        for r, l, u in zip(rows, rlo, rup):
            a = sum(w * x[j] for j, w in r); v = max(v, (l - a) / (1 + abs(l)) if l > -inf else 0, (a - u) / (1 + abs(u)) if u < inf else 0)
        for j, xj in enumerate(x):
            v = max(v, lo[j] - xj, xj - up[j], abs(xj - round(xj)) if it[j] else 0)
        return v
    print(f"== seed {s}: n {len(lo)} m {len(rows)} | highs {h.modelStatusToString(h.getModelStatus())} {h.getInfo().objective_function_value}"
          + (f" (feasible {F.feasible(lp, hx)}, max rel viol {maxviol(hx):.2e})" if hx else "")
          + f" | ours {os_} {ov}" + (f" (feasible {F.feasible(lp, ox)}, max rel viol {maxviol(ox):.2e})" if ox else ""))
