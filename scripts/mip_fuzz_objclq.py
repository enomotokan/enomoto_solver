"""クリークを使う目的の伝播 (試作 `ENOMOTO_MIP_OBJCLQ`) と再スタートの後の SMS の検出 (試作 `ENOMOTO_MIP_SMSRESTART`) を狙った乱数の MIP を作り、
HiGHS と最適値を突き合わせる (python scripts/mip_fuzz_objclq.py 問題数 [開始seed])。analysis/slow_coll_20261219/pigeon.md の 5 節。
- 品目 i を積むかの 0-1 列 y_i (費用 −w_i) と、向き k の 0-1 列 δ_ik。y_i = Σ_k δ_ik (前処理の INTSING が y を消して費用を δ に移す形)。
- 容量の行 Σ size_ik δ_ik ≤ cap (1〜3 本)、同時に積めない向きの組 δ_ik + δ_jl ≤ 1。
- ときどき混ぜる形: y を作らず費用を δ に直に置く、重みの違い、費用が正の列、y_i ≥ y_j の順の行、置けない (上限 0) の列、
  1 台の機械の順序の big-M (開始時刻 s_i、順の 0-1 列 ℓ_ij、s_i + p_i ≤ s_j + M (1 − ℓ_ij)、ℓ_ij + ℓ_ji ≥ y_i + y_j − 1、s_i + p_i ≤ H + M (1 − y_i))、
  積む数の下限 (実行不能も混ざる)。
比較は相対ギャップ 1e-9。印は環境変数で渡す (例: ENOMOTO_MIP_OBJCLQ=1 ENOMOTO_MIP_SMSRESTART=1 ENOMOTO_MIP_THREADS=4。`g`・`n` の確かめは ENOMOTO_MIP_OBJCLQ=gn)。
0-1 列の一部を 1 - x に置き換えた問題も混ぜる (費用が正の列・補変数の文字のクリーク)。"""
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
    ni = g.randint(4, 8) if g.random() < 0.6 else g.randint(15, 40)
    noy = g.random() < 0.15
    same_w = g.random() < 0.6
    lo, up, c, it = [], [], [], []

    def var(l, u, cc, integ):
        lo.append(l); up.append(u); c.append(cc); it.append(integ); return len(lo) - 1

    rows, rlo, rup = [], [], []

    def row(r, l, u):
        rows.append(r); rlo.append(l); rup.append(u)

    y, d = {}, {}
    for i in range(ni):
        w = 1000.0 if same_w else float(g.randint(1, 9) * 100)
        nk = g.randint(1, 3)
        if not noy:
            y[i] = var(0.0, 1.0, -w, True)
        for k in range(nk):
            d[(i, k)] = var(0.0, 0.0 if g.random() < 0.05 else 1.0, (-w if noy else (float(g.randint(0, 2)) if g.random() < 0.15 else 0.0)), True)
        ks = [d[(i, k)] for k in range(nk)]
        if noy:
            row([(j, 1.0) for j in ks], -inf, 1.0)
        else:
            row([(j, 1.0) for j in ks] + [(y[i], -1.0)], 0.0, 0.0)
    for _ in range(g.randint(1, 3)):
        sz = {key: float(g.randint(1, 12)) for key in d}
        tot = sum(sz.values()) / max(1, len(sz)) * ni
        cap = float(int(tot * g.uniform(0.3, 0.8)))
        row([(d[key], sz[key]) for key in d], -inf, cap)
    for _ in range(g.randint(0, 4)):
        (i1, k1), (i2, k2) = g.sample(sorted(d), 2)
        if i1 != i2:
            row([(d[(i1, k1)], 1.0), (d[(i2, k2)], 1.0)], -inf, 1.0)
    if not noy and g.random() < 0.2:
        a, b = g.sample(range(ni), 2)
        row([(y[a], 1.0), (y[b], -1.0)], 0.0, inf)
    if not noy and g.random() < 0.8 and ni <= 8:
        # 1 台の機械: 積む品目は時間 [0, H] に重ならずに並ぶ
        p = [float(g.randint(1, 6)) for _ in range(ni)]
        H = float(int(sum(p) * g.uniform(0.4, 0.9)))
        M = H + max(p)
        s = [var(0.0, H, 0.0, False) for _ in range(ni)]
        for i in range(ni):
            row([(s[i], 1.0), (y[i], M)], -inf, H + M - p[i])
        for i in range(ni):
            for j in range(i + 1, ni):
                lij = var(0.0, 1.0, 0.0, True); lji = var(0.0, 1.0, 0.0, True)
                row([(s[i], 1.0), (s[j], -1.0), (lij, M)], -inf, M - p[i])
                row([(s[j], 1.0), (s[i], -1.0), (lji, M)], -inf, M - p[j])
                row([(lij, 1.0), (lji, 1.0), (y[i], -1.0), (y[j], -1.0)], -1.0, inf)
    if g.random() < 0.1:
        # 積む数の下限 (実行不能も混ざる)
        cols = [y[i] for i in y] if not noy else [d[key] for key in d]
        row([(j, 1.0) for j in cols], float(g.randint(1, ni)), inf)
    if g.random() < 0.4:
        # 0-1 列の一部を x' = 1 - x に置き換える (費用が正の列と補変数の文字のクリーク: `ENOMOTO_MIP_OBJCLQ` の `g` の向きの確かめ)。
        # 目的の定数項は両方のソルバーで同じだけずれるので足さない
        flip = {j for j in range(len(lo)) if it[j] and lo[j] >= 0.0 and up[j] <= 1.0 and g.random() < 0.5}
        for j in flip:
            lo[j], up[j] = 1.0 - up[j], 1.0 - lo[j]
            c[j] = -c[j]
        for r in range(len(rows)):
            sh = sum(a for j, a in rows[r] if j in flip)
            rows[r] = [(j, -a if j in flip else a) for j, a in rows[r]]
            rlo[r] -= sh
            rup[r] -= sh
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
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None, log=bool(os.environ.get("OCFUZZ_LOG")))  # OCFUZZ_LOG=1: ソルバーの記録を出す (試作が動いたかを数える)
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
