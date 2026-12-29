"""拡張の LP の双対から、元の列だけのカットを作る: python cuts.py 前処理の後の MPS P 種類(C か CB) LP の上限秒 [書き出す MPS]
離接 d のつなぎの行の双対 λ をとり、場合 k の多面体 (箱と条件) の上の λx の最大 h_k を小さい LP で求め、λx ≤ Σ h_k z_k を足す (どの λ でも正しい)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from psplit import *
def hmax(P, d, lam):
    """場合ごとの λx の最大 (弱双対ではなく LP の値。数えのためだけに使う)"""
    X = sorted(set(int(j) for r in d.rows for j in r[0]) | set(lam)); pos = {j: q for q, j in enumerate(X)}; n = len(X); K = d.g[2]; h = np.zeros(K)
    act = [tuple(q for q, cs in enumerate(d.cases) if k in cs) for k in range(K)]; memo = {}
    for k in range(K):
        key = tuple((q, d.cases[q][k]) for q in act[k])
        if key not in memo:
            g = highspy.Highs(); g.setOptionValue("output_flag", False); L, U = P.lb[X], P.ub[X]
            g.addCols(n, -np.array([lam.get(j, 0.0) for j in X]), L, U, 0, np.zeros(n, np.int32), np.array([], np.int32), np.array([]))
            for q, b in key: cc, a, _ = d.rows[q]; g.addRow(-INF, b, len(cc), np.array([pos[int(j)] for j in cc], np.int32), np.array(a, float))
            g.run(); s = g.modelStatusToString(g.getModelStatus()); memo[key] = -g.getInfo().objective_function_value if s == "Optimal" else -INF if s == "Infeasible" else INF
        h[k] = memo[key]
    return h
def make(P, e, g):
    y = np.array(g.getSolution().row_dual); by = defaultdict(lambda: defaultdict(float)); ds = {}
    for d, key, r in e.link:
        if abs(y[r]) > 1e-9:
            ds[id(d)] = d
            for j, v in key: by[id(d)][j] += y[r] * v
    out = []; bad = 0
    for d in {id(q[0]): q[0] for q in e.link}.values():  # 条件が箱と両立しない場合は z_k ≤ 0
        h = hmax(P, d, {})
        for k in np.flatnonzero(h == -INF): q, c0 = e.zt(d, [int(k)], 1.0); out.append((q, -c0))
    for i, lam in by.items():
        d = ds[i]; s = max(map(abs, lam.values())); lam = {j: v / s for j, v in lam.items() if abs(v) > 1e-9 * s}; h = hmax(P, d, lam)
        if not np.isfinite(h[h > -INF]).all(): bad += 1; continue
        t = defaultdict(float, lam); c = 0.0; h[h == -INF] = np.nanmin(np.where(np.isfinite(h), h, np.nan)) if np.isfinite(h).any() else 0
        for k in range(d.g[2]): q, c0 = e.zt(d, [k], -h[k]); c += c0; [t.__setitem__(j, t[j] + v) for j, v in q]
        out.append(([(j, v) for j, v in t.items() if abs(v) > 1e-12], -c))
    return out, bad
def addcuts(f, cs):
    h = load(f)
    for c, b in cs: h.addRow(-INF, b, len(c), np.array([j for j, _ in c], np.int32), np.array([v for _, v in c], float))
    return h
if __name__ == "__main__":
    f, p, kinds, tl = sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4]); P = Prob(load(f)); ds, _ = disjunctions(P); e = Ext(P)
    for d in ds:
        if d.kind in kinds: e.add(d, p)
    g = e.model(); z = solve(g, tl); t = time.time(); cs, bad = make(P, e, g); t = time.time() - t; h = addcuts(f, cs); q = h.getLp(); q.integrality_ = []; r = highspy.Highs(); r.setOptionValue("output_flag", False); r.passModel(q)
    print(os.path.basename(f), "拡張", z, "カット", len(cs), "作れず", bad, "作る秒", round(t, 2), "足した LP", solve(r, tl))
    if len(sys.argv) > 5: addcuts(f, cs).writeModel(sys.argv[5])
