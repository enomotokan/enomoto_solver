"""前処理の後の MPS から離接を見つけ、P 組に分けた拡張の LP を作る道具 (highspy・numpy だけを使う)"""
import highspy, numpy as np, os, sys, time
from collections import defaultdict
INF = float("inf")
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    if h.readModel(f) == highspy.HighsStatus.kError: raise RuntimeError("読めない " + f)
    return h
class Prob:
    def __init__(s, h):
        h.ensureColwise(); lp = h.getLp(); A = lp.a_matrix_; s.lp = lp; s.n, s.m = lp.num_col_, lp.num_row_
        s.lb, s.ub = np.array(lp.col_lower_), np.array(lp.col_upper_); s.rl, s.ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
        s.lb[s.lb <= -1e20] = -INF; s.ub[s.ub >= 1e20] = INF; s.rl[s.rl <= -1e20] = -INF; s.ru[s.ru >= 1e20] = INF
        s.int = np.array([int(t) for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(s.n, int)
        st, ix, v = np.array(A.start_), np.array(A.index_), np.array(A.value_)
        c = np.repeat(np.arange(s.n), np.diff(st)); o = np.argsort(ix, kind="stable"); s.rc, s.rv = c[o], v[o]; s.rp = np.searchsorted(ix[o], np.arange(s.m + 1))
        s.cs, s.ci, s.cv = st, ix, v; s.bin = (s.int == 1) & (s.lb == 0) & (s.ub == 1); s.fix = s.lb == s.ub
    def row(s, i): return s.rc[s.rp[i]:s.rp[i + 1]], s.rv[s.rp[i]:s.rp[i + 1]]
class Disj:
    """1 つの塊。cases: 場合の番号 → {行の番号 (rows の中) : 右辺}。zs[k] = (z の列か None, 向き)。z の値は 列 / 1 − 列 / 1 − Σ 列"""
    __slots__ = "g zs rows cases shared kind".split()
def disjunctions(P, tl=60.0):
    t0 = time.time(); out = []; ingub = np.zeros(P.n, bool); gubs = []
    for i in range(P.m):
        c, v = P.row(i); u = P.ru[i]; k = ~P.fix[c]
        if not np.isfinite(u) or len(c) < 2: continue
        if P.bin[c].all() and (v == u).all() and u > 0: gubs.append((i, c, P.rl[i] == u)); ingub[c] |= P.rl[i] == u
    todo = [("g", i, c, eq) for i, c, eq in gubs] + [("y", -1, np.array([j]), False) for j in np.flatnonzero(P.bin & ~ingub)]
    for typ, gi, G, eq in todo:
        if time.time() - t0 > tl: return out, False
        pos = {int(j): k for k, j in enumerate(G)}; K = len(G) + (0 if eq else 1); hit = set()
        for j in G: hit.update(P.ci[P.cs[j]:P.cs[j + 1]].tolist())
        hit.discard(gi); rows = []
        for i in hit:
            c, v = P.row(i); mz = np.array([int(j) in pos for j in c]) if len(c) * 4 > len(pos) or True else None
            r = ~mz
            if not r.any() or r.sum() == 0: continue
            ck = np.zeros(K); ck[[pos[int(j)] for j in c[mz]]] = v[mz]; cc, vv = c[r], v[r]
            for s, b in ((1.0, P.ru[i]), (-1.0, -P.rl[i])):
                if not np.isfinite(b): continue
                a = s * vv; hi = np.where(a > 0, a * P.ub[cc], a * P.lb[cc]).sum(); rhs = b - s * ck
                act = hi > rhs + 1e-6 * (1 + abs(rhs)) if np.isfinite(hi) else np.ones(K, bool)
                if act.any() and np.ptp(rhs[act]) + (~act).sum() > 0: rows.append((cc, a, {int(k): float(rhs[k]) for k in np.flatnonzero(act)}, i))
        if not rows: continue
        par = {}
        def f(x):
            while par.setdefault(x, x) != x: par[x] = par[par[x]]; x = par[x]
            return x
        for cc, *_ in rows:
            q = f(int(cc[0]))
            for j in cc[1:]: par[f(int(j))] = q
        cm = defaultdict(list)
        for r in rows: cm[f(int(r[0][0]))].append(r)
        for R in cm.values():
            d = Disj(); d.g = (typ, G, K, eq); d.rows = [(r[0], r[1], r[3]) for r in R]; d.cases = [r[2] for r in R]
            cs = defaultdict(set)
            for r in R:
                for j in r[0]: cs[int(j)].update(r[2])
            nk = len(set(k for r in R for k in r[2])); sh = [j for j, q in cs.items() if len(q) > 1]
            # 2 つ以上の行・場合にまたがる列だけを共有とみなす
            cnt = defaultdict(int)
            for r in R:
                for j in r[0]: cnt[int(j)] += 1
            sh = [j for j in sh if cnt[j] > 1]; d.shared = sh; d.kind = "S" if len(R) < 2 or nk < 2 or not sh else "C" if any(not P.bin[j] for j in sh) else "B"
            out.append(d)
    return out, True
def splitgroups(d, p):
    X = list(dict.fromkeys(int(j) for r in d.rows for j in r[0])); n = len(X); p = n if p == 0 else min(p, n)
    return {j: (q * p) // n for q, j in enumerate(X)}
class Ext:
    """元の LP に列と行を足す"""
    def __init__(s, P): s.P = P; s.nc = P.n; s.nr = P.m; s.L = []; s.U = []; s.rl = []; s.ru = []; s.ri = []; s.rj = []; s.rv = []; s.link = []
    def col(s, l=-INF, u=INF): s.L.append(l); s.U.append(u); s.nc += 1; return s.nc - 1
    def row(s, it, l, u):
        for j, v in it: s.ri.append(s.nr); s.rj.append(j); s.rv.append(v)
        s.rl.append(l); s.ru.append(u); s.nr += 1; return s.nr - 1
    def zt(s, d, ks, f):
        """f·(Σ_{k∈ks} z_k) を (項, 定数) に"""
        typ, G, K, eq = d.g; t = []; c = 0.0
        for k in ks:
            if k < len(G): t.append((int(G[k]), f))
            else: c += f; t += [(int(j), -f) for j in G]
        return t, c
    def add(s, d, p):
        P = s.P; grp = splitgroups(d, p); K = d.g[2]; dirs = {}; rd = []; expr = []
        for cc, a, _ in d.rows:
            g = defaultdict(list)
            for j, v in zip(cc.tolist(), a.tolist()): g[grp[j]].append((j, v))
            q = []
            for w in g.values():
                w.sort(); s0 = w[0][1]; key = tuple((j, v / s0) for j, v in w)
                if key not in dirs: dirs[key] = len(expr); expr.append(key)
                q.append((dirs[key], s0))
            rd.append(q)
        use = [set() for _ in expr]
        for q, cs in zip(rd, d.cases):
            for e, _ in q: use[e].update(cs)
        w = []
        for e, key in enumerate(expr):
            lo = sum(v * (P.lb[j] if v > 0 else P.ub[j]) for j, v in key); hi = sum(v * (P.ub[j] if v > 0 else P.lb[j]) for j, v in key); cp = {}
            rest = [k for k in range(K) if k not in use[e]]; parts = [(k, [k]) for k in sorted(use[e])] + ([(-1, rest)] if rest else [])
            for k, ks in parts:
                c = cp[k] = s.col()
                for B, sg in ((lo, 1), (hi, -1)):
                    if np.isfinite(B):
                        t, c0 = s.zt(d, ks, -sg * B); s.row([(c, sg)] + t, -c0, INF)
            s.link.append((d, key, s.row([(c, 1.0) for c in cp.values()] + [(j, -v) for j, v in key], 0.0, 0.0))); w.append(cp)
        for q, cs in zip(rd, d.cases):
            for k, b in cs.items():
                t, c0 = s.zt(d, [k], -b); s.row([(w[e][k], v) for e, v in q] + t, -INF, -c0)
    def model(s):
        P = s.P; g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); lp = P.lp; lp.integrality_ = []; g.passModel(lp); k = s.nc - P.n
        if k: g.addCols(k, np.zeros(k), np.array(s.L), np.array(s.U), 0, np.zeros(k, np.int32), np.array([], np.int32), np.array([]))
        r = s.nr - P.m
        if r:
            i, j, v = np.array(s.ri) - P.m, np.array(s.rj), np.array(s.rv, float)
            import scipy.sparse as sp
            A = sp.csr_matrix((v, (i, j)), shape=(r, s.nc)); g.addRows(r, np.array(s.rl), np.array(s.ru), A.nnz, A.indptr[:-1].astype(np.int32), A.indices.astype(np.int32), A.data)
        return g
def solve(g, tl):
    g.setOptionValue("time_limit", tl); t = time.time(); g.run(); return g.getInfo().objective_function_value, g.modelStatusToString(g.getModelStatus()), round(time.time() - t, 2)
