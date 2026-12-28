"""終わりの判定の確かめ (小さい MIP): python nodesweep.py <始めの種> <終わりの種> → 4T で上限なしに解き、そのノード数の前後 (0.3〜1.1 倍) にノード上限を置いて解く。
ENOMOTO_MIP_DEBUG_LIMGAP=1 で条件が標準エラーに出る。「解 = 下界なのに上限で終わり」の回と、最適・下界の食い違い (HiGHS の値と相対 1e-6) を数える"""
import sys, os, re, random
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src = open(R + "/scripts/mip_fuzz_timelimit.py").read().split("\nN = int(sys.argv[1])")[0]; exec(src)
def run(lp, nl):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    return M.solve(mip_rel_gap=1e-9, time_limit=10, threads=4, log=False, **({"node_limit": nl} if nl else {}))
n = lim = eq = bad = 0
for sd in range(int(sys.argv[1]), int(sys.argv[2])):
    lp = gen(sd); h = highs(lp)
    if h[0] != "Optimal": continue
    a = run(lp, None); nn = a.nodes if hasattr(a, "nodes") else a.node_count
    if a.status != "optimal" or nn < 8: continue
    for k in range(24):
        s = run(lp, max(1, round(nn * (0.3 + 0.8 * k / 23)))); n += 1; z, b = s.objective, s.best_bound; t = 1e-6 * (1 + abs(h[1]))
        if s.status != "optimal":
            lim += 1; eq += z is not None and b is not None and abs(z - b) <= 1e-9 * max(1, abs(z))
        bad += (s.status == "optimal" and abs(z - h[1]) > t) or s.status == "infeasible" or (b is not None and b > h[1] + t)
print("回", n, "上限で終わり", lim, "解=下界で上限", eq, "食い違い", bad)
