"""詰め込みの形 (品目の分割行と箱の容量行) を狙った乱数の MIP を作り、HiGHS と最適値を突き合わせる
(python scripts/mip_fuzz_binpack.py 問題数 [開始seed])。analysis/structheur_20261218 の優先順 8 (試作 `ENOMOTO_MIP_BINPACK`・ALNS-CP の `p`)。
- 品目 i を箱 b に入れる 0-1 列 x_ib と、箱を開ける 0-1 列 y_b。品目ごとに Σ_b x_ib = 1、箱ごとに Σ_i a_i x_ib − C_b y_b ≤ r_b (r_b はたいてい 0)。
- ときどき混ぜる形: 箱の費用の違い、x の費用、容量の行を ≥ の向きで書く、開閉の列のない箱、同じ箱に入れられない品目の組、
  置けない (上限 0 の) 列、箱を番号順に開ける行 (y_b ≥ y_{b+1})、整数でない大きさ (DP を使わない)、ほかの行 (品目の数の上限)。
- 実行不能な問題も混ぜる (容量が足りないなど)。
比較は相対ギャップ 1e-9。印は環境変数で渡す (例: ENOMOTO_MIP_BINPACK=1 ENOMOTO_MIP_ALNS_ARMS=cdp ENOMOTO_MIP_THREADS=4)。"""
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
    # 半分は大きめ (根のヒューリスティクスの段まで届くように): 品目 15〜35、箱 5〜14
    ni, nb = (g.randint(15, 35), g.randint(5, 14)) if g.random() < 0.5 else (g.randint(3, 12), g.randint(2, 7))
    frac = g.random() < 0.1
    sizes = [g.randint(1, 9 if ni <= 12 else 40) + (g.choice([0.5, 0.25]) if frac and g.random() < 0.5 else 0) for _ in range(ni)]
    mx = int(-(-max(sizes) // 1))
    cap = [float(g.randint(mx if g.random() < 0.9 else 3, mx + 10 if ni <= 12 else int(2.5 * mx))) for _ in range(nb)]
    hasy = [g.random() < 0.9 for _ in range(nb)]
    ycost = [float(g.choice([1, 1, 1, 2, 3])) for _ in range(nb)]
    xcost = g.random() < 0.3
    # 列: y_b (hasy のものだけ)、x_ib
    lo, up, c, it = [], [], [], []
    yidx = {}
    for b in range(nb):
        if hasy[b]:
            yidx[b] = len(lo); lo.append(0.0); up.append(1.0); c.append(ycost[b]); it.append(True)
    xidx = {}
    for i in range(ni):
        for b in range(nb):
            xidx[(i, b)] = len(lo)
            lo.append(0.0); up.append(0.0 if g.random() < 0.08 else 1.0)
            c.append(float(g.randint(0, 3)) if xcost else 0.0); it.append(True)
    rows, rlo, rup = [], [], []
    for i in range(ni):
        rows.append([(xidx[(i, b)], 1.0) for b in range(nb)]); rlo.append(1.0); rup.append(1.0)
    for b in range(nb):
        r = [(xidx[(i, b)], float(sizes[i])) for i in range(ni)]
        rr = 0.0 if g.random() < 0.9 else float(g.randint(0, 3))
        if hasy[b]:
            r.append((yidx[b], -cap[b]))
        else:
            rr = cap[b]
        if g.random() < 0.2:  # ≥ の向きで書く
            rows.append([(j, -a) for j, a in r]); rlo.append(-rr); rup.append(inf)
        else:
            rows.append(r); rlo.append(-inf); rup.append(rr)
    for _ in range(g.randint(0, 3)):  # 同じ箱に入れられない品目の組
        i1, i2 = g.sample(range(ni), 2)
        for b in range(nb):
            rows.append([(xidx[(i1, b)], 1.0), (xidx[(i2, b)], 1.0)]); rlo.append(-inf); rup.append(1.0)
    if g.random() < 0.3:  # 箱を番号順に開ける
        ys = [b for b in range(nb) if hasy[b]]
        for a, b in zip(ys, ys[1:]):
            rows.append([(yidx[a], 1.0), (yidx[b], -1.0)]); rlo.append(0.0); rup.append(inf)
    if g.random() < 0.2:  # ほかの行: ある箱に入る品目の数の上限
        b = g.randrange(nb)
        rows.append([(xidx[(i, b)], 1.0) for i in range(ni)]); rlo.append(-inf); rup.append(float(g.randint(1, 3)))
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
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None, log=bool(os.environ.get("BPFUZZ_LOG")))  # BPFUZZ_LOG=1: ソルバーの記録を出す (試作が動いたかを数える)
    return s.status, s.objective


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time(); st = {}
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo = ours(lp)
    hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(hs, hs)
    st[hmap] = st.get(hmap, 0) + 1
    ok = (hmap == os_) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
print("bad", bad, "of", N, st, "time %.1f" % (time.time() - t0))
