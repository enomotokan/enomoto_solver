"""小さい乱数の問題で、固定の数え方が正しい (打ち切り値より良い解を切らない) かと、網の min-marginal が LP の値と合うかを確かめる。python3 -W ignore fuzz.py <種の始め> <回数>"""
import sys, numpy as np, scipy.sparse as sp, highspy, tempfile, os
import detect, bound
def gen(rng, f):
    kind = rng.integers(4); n0 = 14; rows = []; rl = []; ru = []; n = n0; lo = np.zeros(40); up = np.ones(40); it = np.ones(40, bool); c = rng.integers(-3, 12, 40).astype(float)
    def add(co, a, b): rows.append(co); rl.append(a); ru.append(b)
    if kind == 0:      # 網 + ナップサック、容量つき、行の符号を乱数で反転
        V = 5; x0 = rng.integers(0, 2, n0); R = [dict() for _ in range(V)]
        for j in range(n0):
            a, b = rng.choice(V + 1, 2, replace=False); up[j] = rng.integers(1, 3)
            if a < V: R[a][j] = -1.
            if b < V: R[b][j] = 1.
        for r in R:
            if not r: continue
            g = rng.choice([-1., 1.]); q = {j: g * v for j, v in r.items()}; b = sum(v * x0[j] for j, v in q.items()); k = rng.integers(3); add(q, b if k != 1 else -np.inf, b if k != 2 else np.inf)
    elif kind == 1:    # 割り当て
        x0 = np.zeros(n0); n = 12
        for i in range(3): add({i * 4 + k: 1. for k in range(4)}, 1, 1)
        for k in range(4): add({i * 4 + k: 1. for i in range(3)}, -np.inf, 1)
    elif kind == 2:    # 開閉つき
        n = 15; it[3:] = rng.random() < .5
        for i in range(3): add({**{3 + 4 * i + k: float(rng.integers(1, 6)) for k in range(4)}, i: -7.}, -np.inf, 0); [add({3 + 4 * i + k: 1., i: -1.}, -np.inf, 0) for k in range(4)]
        for k in range(4): add({3 + 4 * i + k: 1. for i in range(3)}, 1, 1 if rng.random() < .5 else np.inf)
        c[:3] = rng.integers(5, 20, 3)
    else:              # 流れ + x ≤ u y
        n = 20; it[:10] = False; up[:10] = 4; V = 4; x0 = rng.integers(0, 4, 10); R = [dict() for _ in range(V)]; c[:10] = rng.integers(0, 5, 10)
        for j in range(10):
            a, b = rng.choice(V, 2, replace=False); R[a][j] = -1.; R[b][j] = 1.; add({j: 1., 10 + j: -4.}, -np.inf, 0)
        for r in R:
            if r: b = sum(v * x0[j] for j, v in r.items()); add(r, b, b)
    for _ in range(rng.integers(1, 3)):
        q = {int(j): float(rng.integers(1, 9)) for j in rng.choice(n, min(n, 8), replace=False)}; add(q, -np.inf, .6 * sum(v * up[j] for j, v in q.items()) // 1) if rng.random() < .5 else add(q, .3 * sum(q.values()) // 1, np.inf)
    if rng.random() < .6:   # 連続だけの塊 (費用が負で、値が 0 でない) を足し、つなぐ行を 1 本
        e = n; n += 4; it[e:n] = False; up[e:n] = 5; c[e:n] = -rng.integers(1, 9, 4); add({e: 1., e + 1: 2., e + 2: 1.5, e + 3: 1.}, -np.inf, 7.5); add({e: 1., e + 1: 1., 0: 2., 1: 3.}, -np.inf, 6)
    I = [i for i, r in enumerate(rows) for _ in r]; J = [j for r in rows for j in r]; V_ = [v for r in rows for v in r.values()]; p = detect.P(); p.n, p.m = n, len(rows); p.A = sp.csr_matrix((V_, (I, J)), shape=(p.m, n)); p.c = c[:n]; p.lo, p.up, p.int = lo[:n], up[:n], it[:n]; p.rl = np.where(np.isinf(rl), -np.inf, rl); p.ru = np.array(ru, float); h = bound.hi(p, mip=True); h.writeModel(f)
def val(p, j=None, v=None, mip=True, rows=None, c=None):
    a, b = p.lo.copy(), p.up.copy()
    if j is not None: p.lo[j] = p.up[j] = v
    h = bound.hi(p, rows, c, mip=mip); h.run(); p.lo, p.up = a, b
    return h.getInfo().objective_function_value if h.getModelStatus() == highspy.HighsModelStatus.kOptimal else np.inf
def main():
    from collections import Counter
    f = tempfile.mktemp(suffix=".mps"); C = Counter()
    for s in range(int(sys.argv[1]), int(sys.argv[1]) + int(sys.argv[2])):
        rng = np.random.default_rng(s); gen(rng, f); p = detect.load(f); o = val(p)
        if not np.isfinite(o): continue
        h = bound.hi(p); h.run(); sl = h.getSolution(); lp = dict(L=h.getInfo().objective_function_value, y=bound.rowval(p, np.array(sl.row_dual))[0], d=np.array(sl.col_dual), step=0.); ub = o + rng.integers(0, 4); D, _ = detect.all_(p); truth = {}
        for k, st in D.items():
            if k == "net": A = np.diag(1. - 2 * st["flip"]) @ p.A[:].toarray(); B = (A * st["rs"][:, None] * np.where(st["sc"] > 0, st["sc"], 1))[st["rows"]]; assert (np.abs(B[B != 0]) == 1).all() and ((B > 0).sum(0) <= 1).all() and ((B < 0).sum(0) <= 1).all(), "網でない"
            F = []; org = bound.Fix.copy
            bound.Fix.__init__.__globals__["_dbg"] = F; Fi = bound.Fix.__init__
            def ini(self, *a, F=F): Fi(self, *a); F.append(self)
            bound.Fix.__init__ = ini
            try: r = bound.run(p, k, st, lp, o, ub, 5, rng)
            finally: bound.Fix.__init__ = Fi
            C[k] += 1
            assert r["L1"] <= o + 1e-6 * max(1, abs(o)) and r["L0"] >= lp["L"] - 1e-5 * max(1, abs(o)), (s, k, r, o)
            C[k + " 上乗せ"] += (r["st1"][0] - r["rc1"][0]) + (r["st1"][1] - r["rc1"][1]); C[k + " 固定"] += sum(r["rc1"])
            for X in F:
                for fl, z in zip(X.f, X.cuts):
                    for j in np.flatnonzero(fl):
                        vs = range(int(p.lo[j]), int(p.up[j]) + 1)
                        for v in vs:
                            if (j, v) not in truth: truth[j, v] = val(p, j, v)
                        assert sum(truth[j, v] <= z - 1e-6 for v in vs) <= 1, ("誤り", s, k, j, z, [truth[j, v] for v in vs])
        # 網の強さ: 最初の双対での LP の値
        if D["net"]["info"]["two"]:
            st = D["net"]; r = st["rows"]; R = np.ones(p.m, bool); R[r] = False; y = np.where(R, lp["y"], 0); y, con = bound.rowval(p, y); d = p.c - p.A.T @ y; h = bound.hi(p, r, d); h.run(); q = h.getSolution(); x = np.array(q.col_value); st["y"] = np.array(q.row_dual); st["vb"] = None; L = con + h.getInfo().objective_function_value
            class E(bound.Fix):
                def vals(s, j, b): s.got.update(zip(j.tolist(), b.tolist()))
            e = E(p, [None, 1e9]); e.got = {}; bound.margnet(p, st, np.array(q.col_dual), x, L, e, 1e18, rng)
            for j, b in e.got.items():
                v = x[j] + (1 if x[j] < p.up[j] - 1e-9 and x[j] <= p.lo[j] + 1e-9 else -1); t = con + val(p, j, v, False, r, d); C["網の列"] += 1
                assert b <= t + 1e-6, ("網: 値が大きすぎ", s, j, b, t); C["網の一致"] += abs(b - t) < 1e-6 or (np.isinf(b) and np.isinf(t))
    print(dict(C), "誤り 0")
if int(sys.argv[2]): main()
