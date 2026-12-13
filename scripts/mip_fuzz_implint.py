"""暗黙の整数の判定 (双対側、`ENOMOTO_MIP_DUAL_IMPLINT_MULTI`) を狙った乱数の MIP を作り、HiGHS と最適値を突き合わせる
(python scripts/mip_fuzz_implint.py 問題数 [開始seed])。analysis/cutgap_20261213 の 10.3 節。
- 整数列 (0-1 と小さな一般整数) と、費用つきの連続列 (1〜4 本)。連続列は 2〜4 本の不等式行に入る (assign1-5-8 の超過分の列と同じ形)。
- 係数・右辺・境界・費用はほとんど整数。ときどき、判定が成り立たない形 (連続列の係数で割った比が整数でない、右辺が整数でない、
  連続列が等式行にも入る、費用が 0) を混ぜ、判定がそれを見分けるかも確かめる。
- 実行可能な整数の点 x0 を先に決め、行の右辺を x0 の活動量から作るので、どの問題も実行可能。
比較は相対ギャップ 1e-9。印は環境変数で渡す (例: ENOMOTO_MIP_DUAL_IMPLINT_MULTI=1 ENOMOTO_MIP_THREADS=4)。"""
import os, random, sys, time
import highspy
from enomoto_solver import Model
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import highs_ver; highs_ver.report()
except (NameError, ImportError):
    pass
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    ni = g.randint(3, 14); nc = g.randint(1, 4); n = ni + nc
    lo, up, c, it = [], [], [], []
    for j in range(ni):
        if g.random() < 0.6: l, u = 0.0, 1.0
        else: l, u = float(-g.randrange(3)), float(g.randrange(1, 6))
        lo.append(l); up.append(u); c.append(float(g.randint(-6, 6))); it.append(True)
    for j in range(nc):
        l = float(-g.randrange(4)) if g.random() < 0.3 else 0.0
        u = l + g.randrange(5, 25) if g.random() < 0.7 else inf
        if g.random() < 0.1: u = l + 7.5  # 整数でない上限 (判定は成り立たない)
        cc = float(g.choice([1, 2, 3, -1, -2])) if g.random() < 0.9 else 0.0
        lo.append(l); up.append(u); c.append(cc); it.append(False)
    x0 = []
    for j in range(n):
        if it[j]: x0.append(float(g.randint(int(lo[j]), int(up[j]))))
        else: x0.append(float(round(lo[j] + g.randrange(0, 5))) if up[j] == inf else float(min(up[j], lo[j] + g.randrange(0, 5))))
    rows, rlo, rup = [], [], []

    def add(r, kind):
        act = sum(v * x0[j] for j, v in r)
        if kind == "le": rlo.append(-inf); rup.append(act + g.randrange(0, 3))
        elif kind == "ge": rlo.append(act - g.randrange(0, 3)); rup.append(inf)
        elif kind == "rng": rlo.append(act - g.randrange(0, 3)); rup.append(act + g.randrange(0, 3))
        else: rlo.append(act); rup.append(act)
        rows.append(r)

    for k in range(nc):
        j = ni + k
        for _ in range(g.randint(2, 4)):
            d = g.choice([1, 1, 1, 2, 3])
            a = float(d * g.choice([1, -1]))
            r = {j: a}
            for _ in range(g.randint(1, min(ni, 6))):
                q = g.randrange(ni)
                v = float(d * g.randint(-4, 4))
                if g.random() < 0.08: v += 0.5  # 比が整数でない (判定は成り立たない)
                if v != 0: r[q] = v
            if g.random() < 0.15:  # ほかの連続列も入れる
                q = ni + g.randrange(nc)
                if q != j: r[q] = float(d * g.choice([1, -1]))
            kind = g.choice(["le", "ge", "ge", "rng"]) if g.random() > 0.05 else "eq"
            add(list(r.items()), kind)
            if g.random() < 0.05: rlo[-1] = rlo[-1] + 0.5 if rlo[-1] > -inf else rlo[-1]  # 整数でない右辺 (実行可能性は保つ向き)
    for _ in range(g.randint(1, 4)):  # 整数列だけの行
        r = {}
        for _ in range(g.randint(2, min(ni, 6))):
            q = g.randrange(ni); v = float(g.randint(-5, 5))
            if v != 0: r[q] = v
        if r: add(list(r.items()), g.choice(["le", "ge", "eq"]))
    # 有界にする
    big = sum(abs(v) for v in x0) + 30
    rows.append([(j, 1.0) for j in range(n)]); rlo.append(-big); rup.append(big)
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    return s.status, s.objective


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo = ours(lp)
    hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(hs, hs)
    ok = (hmap == os_) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
print("bad", bad, "of", N, "time %.1f" % (time.time() - t0))
