"""前処理の LCG の被約費用の固定 (prelcg::after_first_lp) の型の fuzz (analysis/prelcg_20261206 の 13 節、nu25-pr12 の誤答の型):
上限のない一般整数列 (目的 0 で等式の行に入り、最初の LP で被約費用がほぼ 0 になる) と、目的に刻み (5 の倍数) のある 0-1 列の問題を作り、
HiGHS と最適値を突き合わせる。前処理の LCG (ENOMOTO_MIP_PRELCG=A など) をつけて回す。
python analysis/prelcg_20261206/fuzz_rcbig.py 問題数 [開始seed] [big]
big: 上限のない列の半分に巨大な有限の上限 9.2e17 を置く (数学的には同じ問題)。2026-12-07 の時点で、既定でも 300 問に 4 問の誤答が出る
(前処理の LCG と別の、巨大な有限の境界の扱いの弱さ。13 節)"""
import os, random, sys, time, highspy
from enomoto_solver import Model
inf = float('inf')


def gen(seed):
    g = random.Random(seed)
    nb = g.randint(6, 30)   # 0-1 列 (目的は 5 の倍数)
    ng = g.randint(2, 8)    # 上限のない一般整数列 (目的 0 か 5 の倍数)
    n = nb + ng
    lo = [0.0] * n; up = [1.0] * nb + [inf] * ng
    c = [5.0 * g.randint(1, 20) for _ in range(nb)] + [0.0 if g.random() < 0.6 else 5.0 * g.randint(0, 3) for _ in range(ng)]
    it = [True] * n
    x0 = [float(g.random() < 0.5) for _ in range(nb)] + [float(g.randint(0, 6)) for _ in range(ng)]
    rows = []; rlo = []; rup = []
    # 一般整数列ごとに、0-1 列との等式 (一般整数列 = 0-1 列の重みつきの和 + 定数) か、その上下の不等式を作る
    for k in range(ng):
        j = nb + k
        sub = g.sample(range(nb), min(nb, g.randint(2, 6)))
        r = [(i, float(g.randint(1, 3))) for i in sub] + [(j, -1.0)]
        act = sum(v * x0[i] for i, v in r)
        t = g.randrange(3)
        if t == 0: rlo.append(act); rup.append(act)
        elif t == 1: rlo.append(-inf); rup.append(act + g.randint(0, 2))
        else: rlo.append(act - g.randint(0, 2)); rup.append(inf)
        rows.append(r)
    # 0-1 列の被覆・詰め込みの行
    for _ in range(g.randint(2, 10)):
        sub = g.sample(range(nb), min(nb, g.randint(2, 7)))
        r = [(i, 1.0) for i in sub]
        act = sum(x0[i] for i in sub)
        if g.random() < 0.5: rlo.append(max(1.0, act) if act >= 1 else act); rup.append(inf)
        else: rlo.append(-inf); rup.append(max(act, 1.0))
        rows.append(r)
    # 一般整数列の和の下限 (目的 0 の列を動かす)
    rows.append([(nb + k, 1.0) for k in range(ng)]); rlo.append(sum(x0[nb:]) - g.randint(0, 3)); rup.append(inf)
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j], up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    # 上限のない列の一部に、0 に近い被約費用の固定が作る巨大な有限の上限 (nu25-pr12 では 9.2e17) を置く (数学的には同じ問題)
    big = random.Random(hash(tuple(c)) & 0xffff)
    M = Model(); xs = [M.add_variable(int, lo[j], up[j] if up[j] < inf or not BIG or big.random() < 0.5 else 9.2e17) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    # Model.solve は ENOMOTO_MIP_THREADS を見ない (threads を渡さなければ既定 = CPU の数 + 1 の半分) ので、ここで渡す (HEQ1 の指摘)
    th = int(os.environ.get("ENOMOTO_MIP_THREADS", "0")) or None
    s = M.solve(mip_rel_gap=1e-9, threads=th)
    return s.status, s.objective


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
BIG = len(sys.argv) > 3 and sys.argv[3] == 'big'
bad = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo = ours(lp)
    hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    ok = (hmap == os_) and (hmap != 'optimal' or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo)
print("bad", bad, "of", N, "time %.1f" % (time.time() - t0))
