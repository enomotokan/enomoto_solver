"""順番の式の弧の検出、持ち上げた行 (ア)・部分巡回のカット (イ)・容量で右辺を下げたカット (ウ) の分離。証明は README の 1 節"""
import sys, os, collections, math, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../bound18_20261229")
from mlib import *
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_flow, connected_components, breadth_first_order
INF = 1e29

def detect(a):
    """arcs: (u, v, 文字 (列, 値), 間隔)、cl: 「高々 1 つ」の組 (文字の集合) の一覧、of: 文字 → 組の番号"""
    n, m = a["n"], a["m"]; lb, ub = a["lb"], a["ub"]; bn = (a["integ"] > 0) & (lb >= 0) & (ub <= 1) & (lb < ub)
    cols = np.repeat(np.arange(n), np.diff(a["st"])); nb = np.bincount(a["ix"], weights=~bn[cols], minlength=m); ln = np.bincount(a["ix"], minlength=m)
    # 端点の対は、0-1 でない列の正の数 × 負の数が行の長さ以下の行だけで総当たり (手間が非零の数に比例)
    np_ = np.bincount(a["ix"], weights=~bn[cols] & (a["v"] > 0), minlength=m); cand = np.flatnonzero((np_ > 0) & (nb > np_) & (ln > nb) & (np_ * (nb - np_) <= ln)); keep = np.zeros(m, bool); keep[cand] = True
    if not len(cand): return [], [], {}
    def get(rows):
        k = np.zeros(m, bool); k[rows] = True; s = k[a["ix"]]; i, c, v = a["ix"][s], cols[s], a["v"][s]; o = np.argsort(i, kind="stable"); i, c, v = i[o], c[o], v[o]
        p = np.searchsorted(i, rows); q = np.searchsorted(i, rows, side="right"); return {int(r): (c[x:y], v[x:y]) for r, x, y in zip(rows, p, q)}
    # 組は、候補の行に出る 0-1 列だけに絞って作る
    s = keep[a["ix"]] & bn[cols]; inter = np.zeros(n, bool); inter[cols[s]] = True
    cnt = np.bincount(a["ix"], weights=inter[cols], minlength=m); crow = np.flatnonzero((nb == 0) & (cnt >= 2)); cl, of = [], collections.defaultdict(list)
    for r, (c, v) in get(crow).items():
        for sg, b in ((1, a["ru"][r]), (-1, -a["rl"][r])):
            if abs(b) > INF: continue
            w = sg * v; b = b - w[w < 0].sum()
            if b <= 0: continue
            q = np.abs(w) > b / 2 + 1e-9 * abs(b); q &= inter[c]
            if q.sum() < 2: continue
            L = frozenset((int(j), int(x > 0)) for j, x in zip(c[q], w[q]))
            for l in L: of[l].append(len(cl))
            cl.append(L)
    arcs = {}
    for r, (c, v) in get(cand).items():
        o = ~bn[c]; D, dv = c[o], v[o]; C, V = c[~o], v[~o]
        pairs = [(x, y) for x in range(len(D)) for y in range(len(D)) if dv[x] > 0 and dv[y] == -dv[x]]
        if not pairs: continue
        for sg, b in ((1, a["ru"][r]), (-1, -a["rl"][r])):
            if abs(b) > INF: continue
            W = sg * V; neg = W[W < 0].sum(); dw = sg * dv; lo = np.where(dw > 0, dw * lb[D], dw * ub[D]); lo[lo < -INF] = -np.inf; ni = np.isinf(lo).sum(); fs = lo[~np.isinf(lo)].sum()
            for x, y in pairs:
                k0, k1 = int(np.isinf(lo[x])), int(np.isinf(lo[y]))
                if ni > k0 + k1: continue
                rest = fs - (0 if k0 else lo[x]) - (0 if k1 else lo[y]); A = dv[x]; u, w = (D[x], D[y]) if sg > 0 else (D[y], D[x])
                if neg + rest + np.abs(W).max() * 1.0 + abs(neg) - b <= 0: continue
                for k in range(len(C)):
                    l = (int(C[k]), int(W[k] > 0)); mn = neg + rest + abs(W[k])
                    if neg < 0 and l in of:
                        S = set(of[l])
                        for t in range(len(C)):
                            if t != k and W[t] < 0 and S.intersection(of.get((int(C[t]), 1), ())): mn -= W[t]
                    g = (mn - b) / A
                    if g >= 1e-4:
                        key = (int(u), int(w), l); arcs[key] = max(arcs.get(key, 0), g)
    return [(u, v, l, g) for (u, v, l), g in arcs.items()], cl, of

def scc(arcs):
    """閉路に乗る弧だけを残す"""
    N = sorted({x for t in arcs for x in t[:2]}); id = {x: i for i, x in enumerate(N)}
    if not N: return [], 0
    M = csr_matrix((np.ones(len(arcs)), ([id[t[0]] for t in arcs], [id[t[1]] for t in arcs])), shape=(len(N),) * 2); k, lab = connected_components(M, directed=True, connection="strong")
    A = [t for t in arcs if lab[id[t[0]]] == lab[id[t[1]]]]; return A, len({lab[id[t[0]]] for t in A})

class Sep:
    def __init__(s, a, arcs, cl, of):
        s.a, s.all = a, arcs; s.arcs, s.ncomp = scc(arcs); s.out, s.inn = collections.defaultdict(list), collections.defaultdict(list); s.of = of
        for k, t in enumerate(arcs): s.out[t[0]].append(k); s.inn[t[1]].append(k)
        s.cyc = {id(t) for t in s.arcs}; s.incyc = [id(t) in s.cyc for t in arcs]
    def groups(s, side, val, only=True):
        """節点ごとに、値の和が最大の組 (弧の番号の列)"""
        res = {}
        for i, K in side.items():
            if only: K = [k for k in K if s.incyc[k]]
            if not K: continue
            d = collections.defaultdict(list)
            for k in K:
                for q in s.of.get(s.all[k][2], ()): d[q].append(k)
            best = [max(K, key=lambda k: val[k])]; bv = (val[best[0]], 1)
            for q, L in d.items():
                # 同じ文字の弧が 2 本以上あれば最大の間隔のもの 1 本に (和は文字ごとに 1 回)
                w = sum(val[k] for k in L); 
                if (w, len(L)) > bv and len({s.all[k][2] for k in L}) == len(L): best, bv = L, (w, len(L))
            res[i] = best
        return res
    def viol(s, C, x):
        """行の破れ (係数の長さで割った値) の大きい順"""
        r = [(d, b, (sum(c * x[j] for j, c in d.items()) - b) / math.sqrt(sum(c * c for c in d.values()))) for d, b in C]; return sorted((t for t in r if t[2] > 1e-4), key=lambda t: -t[2])
    def vals(s, x): return [x[l[0]] if l[1] else 1 - x[l[0]] for _, _, l, _ in s.all]
    def row(s, K, rhs):
        d = collections.defaultdict(float)
        for k in K:
            j, v = s.all[k][2]
            if v: d[j] += 1
            else: d[j] -= 1; rhs -= 1
        return dict(d), rhs
    def sec(s, x, cap=False):
        """(イ) と cap なら (ウ)。破れたカットの一覧 [(係数, 右辺, 破れ, 種類)]"""
        val = s.vals(x); cuts = {}; Qo, Qi = s.groups(s.out, val), s.groups(s.inn, val); both = set(k for K in Qo.values() for k in K) & set(k for K in Qi.values() for k in K)
        def add(S, K, rhs, ty):
            v = sum(val[k] for k in K) - rhs
            if v > 1e-4:
                d, r = s.row(K, rhs); cuts[(frozenset(d.items()), r)] = (d, r, v / math.sqrt(len(K)), ty)
        def evalS(S):
            S = set(S)
            for Q, h in ((Qo, 1), (Qi, 0)): add(S, [k for i in S for k in Q.get(i, ()) if s.all[k][h] in S], len(S) - 1, "sec")
            if cap:
                K = [k for i in S for k in Qo.get(i, ()) if k in both and s.all[k][1] in S]; w = {}
                for k in K: _, j, _, g = s.all[k]; w[j] = min(w.get(j, g), g)
                L, U = s.a["lb"], s.a["ub"]; c = max(U[j] for j in S) - min(L[j] - w.get(j, 0) for j in S)
                if c < INF and c > 0 and w: add(S, K, len(S) - math.ceil(sum(w.values()) / c - 1e-6), "cap")
        for Q, h in ((Qo, 1), (Qi, 0)):
            N = sorted(Q); id = {i: t for t, i in enumerate(N)}; n = len(N); E = [(id[s.all[k][1 - h]], id[s.all[k][h]], val[k]) for i in N for k in Q[i] if val[k] > 1e-6 and s.all[k][h] in id]
            if not E: continue
            M = csr_matrix(([e[2] for e in E], ([e[0] for e in E], [e[1] for e in E])), shape=(n, n)); kk, lab = connected_components(M, directed=True, connection="strong"); comp = collections.defaultdict(list)
            for t in range(n): comp[lab[t]].append(t)
            tot = np.zeros(n)
            for i in N: tot[id[i]] = sum(val[k] for k in Q[i])
            for C in comp.values():
                if len(C) < 2: continue
                loc = {t: z for z, t in enumerate(C)}; m = len(C); SC = 10 ** 6; F = []; leave = np.zeros(m)
                for p, q, w in E:
                    if p in loc:
                        if q in loc: F.append((loc[p], loc[q], int(w * SC)))
                        else: leave[loc[p]] += w
                cp = [max(0, int((max(0, 1 - tot[t]) + leave[loc[t]]) * SC)) for t in C]
                dd = collections.defaultdict(int)
                for p, q, w in F: dd[(p, q)] += w
                for t in range(m): dd[(t, m)] += cp[t]
                G = csr_matrix((np.array(list(dd.values()), np.int32), ([e[0] for e in dd], [e[1] for e in dd])), shape=(m + 1, m + 1)); done = set()
                evalS([N[t] for t in C])
                for r in range(m):
                    if r in done: continue
                    f = maximum_flow(G, r, m)
                    if f.flow_value >= SC - 100 and not cap: continue
                    R = G - f.flow; R.data[R.data < 0] = 0; R.eliminate_zeros(); S = breadth_first_order(R, r, return_predecessors=False)
                    if m in S: continue
                    if f.flow_value < SC - 100: done.update(int(t) for t in S)
                    evalS([N[C[t]] for t in S])
                if cap:
                    # 端数のままの容量の条件: 近傍を大きい弧の順につないだ集合 (Kruskal の途中の塊) を候補にする
                    par = list(range(m)); mem = [[t] for t in range(m)]
                    def find(z):
                        while par[z] != z: z = par[z]
                        return z
                    for p, q, w in sorted(F, key=lambda e: -e[2]):
                        p, q = find(p), find(q)
                        if p == q: continue
                        if len(mem[p]) < len(mem[q]): p, q = q, p
                        par[q] = p; mem[p] += mem[q]; evalS([N[C[t]] for t in mem[p]])
        return sorted(cuts.values(), key=lambda c: -c[2])
    def lifted(s, val=None):
        """(ア): 弧ごとの行と、u だけの行。[(係数, 右辺)]"""
        L, U = s.a["lb"], s.a["ub"]; res = []; val = val or [1.0] * len(s.all); Qo, Qi = s.groups(s.out, val, False), s.groups(s.inn, val, False)
        def lit(d, r, k, c):
            j, v = s.all[k][2]
            if v: d[j] += c
            else: d[j] -= c; r -= c
            return r
        def up(i, K, skip, d, r):
            for k in K:
                t = s.all[k]; c = U[i] - U[t[1]] + t[3]
                if k != skip and c > 1e-9: r = lit(d, r, k, c)
            return r
        def lo(j, K, skip, d, r):
            for k in K:
                t = s.all[k]; c = L[t[0]] + t[3] - L[j]
                if k != skip and c > 1e-9: r = lit(d, r, k, c)
            return r
        for i, K in Qo.items():
            if U[i] < INF: d = collections.defaultdict(float); d[i] = 1; r = up(i, K, -1, d, U[i]); res.append((d, r))
        for j, K in Qi.items():
            if L[j] > -INF: d = collections.defaultdict(float); d[j] = -1; r = lo(j, K, -1, d, -L[j]); res.append((d, r))
        for k, (i, j, _, g) in enumerate(s.all):
            if U[i] > INF or L[j] < -INF: continue
            b = U[i] - L[j]; d = collections.defaultdict(float); d[i] += 1; d[j] -= 1; r = lit(d, b, k, b + g)
            if k in Qo.get(i, ()): r = up(i, Qo[i], k, d, r)
            if k in Qi.get(j, ()): r = lo(j, Qi[j], k, d, r)
            res.append((d, r))
        return [(dict(d), r) for d, r in res if len(d) > 1 and all(abs(c) < INF for c in d.values())]
    def dl(s):
        """参考: Desrochers & Laporte の逆向きの項 (u の解を切るので試作には使わない)。逆の弧があり、間隔が同じ対だけ"""
        L, U = s.a["lb"], s.a["ub"]; by = {(t[0], t[1]): t for t in s.all}; res = []
        for i, j, l, g in s.all:
            t = by.get((j, i)); b = U[i] - L[j]
            if t is None or b > INF or not l[1] or not t[2][1]: continue
            res.append(({i: 1.0, j: -1.0, l[0]: b + g, t[2][0]: b - t[3]}, b))
        return res
