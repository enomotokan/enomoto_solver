"""流れの網の検出と、行き先ごとに分けた LP (README 1 節)。python fsplit.py 問題名 [上限秒]。highspy だけを使う。"""
import sys, os, time, collections, json, math
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D + "/../../bound18_20261229")
from mlib import *
INF = 1e29

class Net:
    """nodes: 行の番号、f: 行の倍率、arcs: 列 -> (入る節点 or None, 出る節点 or None, 1 単位の流れ)"""
    def __init__(s): s.nodes, s.f, s.arcs = [], {}, {}

def switches(a, R, inarc):
    """切り替えの行の一覧 (列の側 {x: c > 0}, 整数の側 {(y, 裏返しか): M > 0}, r ≥ 0): Σ c (x − lb) ≤ Σ M y + r。
    整数列は下限 0。係数が正の整数列は、r が負にならない間だけ大きい順に裏返す (網の枝になる整数列は枝の側に置く)。
    x ≤ M y' の y' が連続なら、y' ≤ N u の行を代入して 1 段ずつ整数列までたどる"""
    out, two = [], collections.defaultdict(list)
    for i, (c, v) in enumerate(R):
        if len(c) < 2: continue
        for s, r in ((1, a["ru"][i]), (-1, -a["rl"][i])):
            if abs(r) > INF: continue
            X, Y, pos, bad = {}, {}, [], False
            for j, x in zip(c, s * v):
                l = a["lb"][j]
                if x < 0:
                    if a["integ"][j] and l == 0: Y[(j, 0)] = -x
                    elif len(c) == 2 and l == 0: Y[(j, 0)] = -x
                    elif a["ub"][j] < INF: r -= x * a["ub"][j]
                    else: bad = True; break
                else:
                    if l < -INF: bad = True; break
                    r -= x * l
                    if a["integ"][j] and j not in inarc and l == 0 and a["ub"][j] < INF: pos.append((x * a["ub"][j], x, j))
                    else: X[j] = x
            if bad or r < 0: continue
            for t, x, j in sorted(pos, reverse=True):
                if r - t >= 0: r -= t; Y[(j, 1)] = x
            if not X or not Y: continue
            y = next(iter(Y))
            if len(c) == 2 and not a["integ"][y[0]]:
                if r == 0: two[next(iter(X))].append((y[0], X[next(iter(X))], Y[y]))
            else: out.append((X, Y, r))
    by = collections.defaultdict(list)
    for X, Y, r in out:
        if len(X) == 1: by[next(iter(X))].append((X, Y, r))
    def low(j, seen):
        L = []
        for y, c, M in two.get(j, []):
            if y in seen: continue
            for X, Y, r in by.get(y, []) + low(y, seen | {y}): q = M / X[y] if y in X else M; L.append(({j: c}, {k: q * m for k, m in Y.items()}, q * r))
        return L
    for j in list(two): out += low(j, {j})
    return out

def nets(a, R, tl=60):
    """行を 1 本ずつ足して網を育てる。等式で、どの列も下限が有限な行だけ。1 本の行は高々 1 つの網に入れるが、枝が 3 行以上に出る (部品の展開) ときは、入らなかった行を種に、使った行も再び使って別の網を作る"""
    t0 = time.time(); m = a["m"]
    ok = [a["rl"][i] == a["ru"][i] and len(R[i][0]) >= 2 and all(a["lb"][j] > -INF for j in R[i][0]) for i in range(m)]
    occ = collections.defaultdict(list)
    for i in range(m):
        if ok[i]:
            for j, x in zip(*R[i]): occ[j].append((i, x))
    done, res = set(), []
    for r0 in sorted((i for i in range(m) if ok[i]), key=lambda i: -len(R[i][0]) if False else i):
        if r0 in done or time.time() - t0 > tl: continue
        N = Net(); ent = {}  # 列 -> [(節点, 倍した係数)]
        def fits(i):
            f = None
            for j, x in zip(*R[i]):
                e = ent.get(j)
                if not e: continue
                if len(e) == 2: return None
                g = -e[0][1] / x
                if f is None: f = g
                elif f != g: return None
            return f
        def add(i, f):
            N.nodes.append(i); N.f[i] = f
            for j, x in zip(*R[i]): ent.setdefault(j, []).append((i, f * x))
        add(r0, 1.0); q = collections.deque([r0]); bad = set()
        while q:
            i = q.popleft()
            for j in R[i][0]:
                if len(ent[j]) == 2: continue
                C = []
                for k, _ in occ[j]:
                    if k in N.f or k in bad: continue
                    f = fits(k)
                    if f is None: bad.add(k)
                    else: C.append((f * N.f[i] < 0, k, f))
                if C: _, k, f = min(C); add(k, f); q.append(k)
        done |= set(N.nodes)
        if len(N.nodes) < 2: continue
        # 向き: 係数 > 0 を入る流れとする
        for j, e in ent.items():
            h = [i for i, x in e if x > 0]; t = [i for i, x in e if x < 0]
            N.arcs[j] = (h[0] if h else None, t[0] if t else None, abs(e[0][1]))
        res.append(N)
    return res

def rhs(a, R, N):
    d = {}
    for i in N.nodes: d[i] = N.f[i] * (a["rl"][i] - sum(x * a["lb"][j] for j, x in zip(*R[i]) if a["lb"][j] != 0))
    return d

def plan(a, R, sw, N, sign, T=10**9):
    """sign=1 は行き先ごと、-1 は出どころごと (向きを逆にする)。per: 行き先 -> 枝、grp: 切り替えの組 ({枝: c / u}, Y, r)。1 つの組の枝は、どの道も高々 1 本しか通らない。T: 行き先から枝 T 本まで (その先の節点は出どころとみなし、つり合いの行を置かない = 行を落とすだけ)"""
    d = {i: sign * v for i, v in rhs(a, R, N).items()}
    arcs = {j: (h, t, u) if sign > 0 else (t, h, u) for j, (h, t, u) in N.arcs.items()}
    into, outof = collections.defaultdict(list), collections.defaultdict(list)
    for j, (h, t, u) in arcs.items():
        if h is not None: into[h].append(j)
        if t is not None: outof[t].append(j)
    st = [i for i in N.nodes if d[i] < 0] + [h for h, t, u in arcs.values() if t is None and h is not None]; reach = set(st)
    while st:
        for j in outof[st.pop()]:
            h = arcs[j][0]
            if h is not None and h not in reach: reach.add(h); st.append(h)
    grp = []
    for X, Y, r in sw:
        L = [(j, c / arcs[j][2]) for j, c in X.items() if j in arcs and arcs[j][0] is not None]
        if not L: continue
        # 逆向きの対、同じ節点から出る枝、同じ節点に入る枝をまとめる
        rest = L
        while rest:
            opts = collections.defaultdict(list)
            for j, c in rest:
                h, t, u = arcs[j]
                if t is not None: opts[(0, t)].append((j, c)); opts[(2, min(h, t), max(h, t))].append((j, c))
                opts[(1, h)].append((j, c))
            b = max(opts.values(), key=len); grp.append((dict(b), Y, r)); e = {j for j, _ in b}; rest = [x for x in rest if x[0] not in e]
    for j, (h, t, u) in arcs.items():
        if a["integ"][j] and a["lb"][j] == 0 and h is not None: grp.append(({j: 1.0}, {(j, 0): u}, 0.0))
    ing = collections.defaultdict(list)
    for q, (G, Y, r) in enumerate(grp):
        for j in G: ing[j].append(q)
    per, gain = {}, 0
    for k in N.nodes:
        if d[k] <= 0: continue
        seen, st, A, dep = {k}, collections.deque([k]), [], {k: 0}
        while st:
            i = st.popleft()
            if dep[i] >= T: continue
            for j in into[i]:
                h, t, u = arcs[j]
                if t is not None and (t not in reach or t == k): continue
                A.append(j)
                if t is not None and t not in seen: seen.add(t); st.append(t); dep[t] = dep[i] + 1
        S = set(A); Q = {q for j in A for q in ing[j]}
        Q = [q for q in Q if any(M > d[k] * (1 + 1e-9) * max(c for j, c in grp[q][0].items() if j in S) for M in grp[q][1].values())]
        if Q: per[k] = (A, Q, {i for i in seen if dep[i] < T}); gain += len(Q)
    return dict(d=d, arcs=arcs, grp=grp, per=per, gain=gain)

def block(a, P, keys=None, nc=0):
    """足す列と行: (列の数, 行 [(項, 下限, 上限)])。元の列は番号のまま、足す列は nc から"""
    d, arcs, grp = P["d"], P["arcs"], P["grp"]; rows = []; n0 = nc; H = highspy.kHighsInf
    tot, srct = collections.defaultdict(list), collections.defaultdict(list)
    for k, (A, Q, V) in P["per"].items():
        if keys is not None and k not in keys: continue
        bal = collections.defaultdict(list); nodes = V; f = {}
        for j in A:
            hh, t, u = arcs[j]; c = f[j] = nc; nc += 1; tot[j].append(c); bal[hh].append((c, 1.0))
            if t in V: bal[t].append((c, -1.0))
        for q in Q:
            G, Y, r = grp[q]; L = [(j, c) for j, c in G.items() if j in f]; dk = d[k] * max(c for _, c in L); up = min(r, dk); T = [(f[j], c) for j, c in L]
            for (y, fl), M in Y.items():
                m = min(M, dk)
                if fl: T.append((y, m)); up += m * a["ub"][y]
                else: T.append((y, -m))
            rows.append((T, -H, up))
        for i in nodes:
            if d[i] < 0: bal[i].append((nc, 1.0)); srct[i].append(nc); nc += 1
            r = d[k] if i == k else 0.0; rows.append((bal[i], r, r))
    for j, L in tot.items(): u = arcs[j][2]; rows.append(([(c, 1.0) for c in L] + [(j, -u)], -H, -u * a["lb"][j] if a["lb"][j] else 0.0))
    for i, L in srct.items(): rows.append(([(c, 1.0) for c in L], -H, -d[i]))
    return nc - n0, rows

def addrows(g, rows):
    st = np.cumsum([0] + [len(r[0]) for r in rows])[:-1].astype(np.int32); ix = np.array([c for r in rows for c, _ in r[0]], np.int32); v = np.array([x for r in rows for _, x in r[0]], float)
    g.addRows(len(rows), np.array([r[1] for r in rows], float), np.array([r[2] for r in rows], float), len(ix), st, ix, v)

def extended(h, a, Ps, relax=True):
    """全部の網の書き換えを足した問題"""
    g = highspy.Highs(); g.setOptionValue("output_flag", False); lp = h.getLp()
    if relax: lp.integrality_ = []
    g.passModel(lp); nc = a["n"]; rows = []
    for P in Ps: k, r = block(a, P, None, nc); nc += k; rows += r
    k = nc - a["n"]; g.addVars(k, np.zeros(k), np.full(k, highspy.kHighsInf)); addrows(g, rows); return g

def scan(p):
    h = load(p); a = arrays(h); R = rows_of(a); NN = nets(a, R); sw = switches(a, R, {j for N in NN for j in N.arcs}); return h, a, R, sw, NN
def plans(a, R, sw, NN, sign, T=10**9): return [P for P in (plan(a, R, sw, N, sign, T) for N in NN) if P["gain"]]
def ncol(Ps): return sum(len(q[0]) for P in Ps for q in P["per"].values())

if __name__ == "__main__":
    p = sys.argv[1]; tl = float(sys.argv[2]) if len(sys.argv) > 2 else 120.0; t0 = time.time()
    h, a, R, sw, NN = scan(p); base = lpval(h, time_limit=tl); print(p, "LP", base[:2], "nets", len(NN), "sw", len(sw), "detect", round(time.time() - t0, 2))
    for sign in (1, -1):
        Ps = plans(a, R, sw, NN, sign); nc = ncol(Ps)
        print(" sign", sign, "nets", len(Ps), "sinks", sum(len(P["per"]) for P in Ps), "cols", nc, "gain", sum(P["gain"] for P in Ps), flush=True)
        if not Ps or nc > 3e6: continue
        g = extended(h, a, Ps); g.setOptionValue("time_limit", tl); t = time.time(); g.run()
        print("  LP", g.getInfo().objective_function_value, g.modelStatusToString(g.getModelStatus()), round(time.time() - t, 2), "cols", g.getNumCol(), "rows", g.getNumRow(), flush=True)
