"""関門の後の調べ (計測なし): k の順は作り手の順とどこが違うか。python3 diffk.py 問題 ... (×1 と q3 の mps を読む)
q3 を入力にした k の順 (kind_orders と同じ手順。乱れの値が Rust のログと合うかも見る) を、作り手の順 (×1)・混ぜた順 (q3) と比べる。
 行内・列内 = 行ごと・列ごとの間隔の乱れ (order_breaks を行と列に分けた物。小さいほど規則的)
 対応 = 種類の組 (行の種類, 列の種類) ごとに、行の順位と、その行の相手の順位の平均との |順位相関|。非零の数で重み付け (1 に近いほどそろう)
 順 = 作り手の順と k の順の、種類の中での |順位相関| / 隣 = 作り手の順で隣どうしの組が k でも隣どうしの割合"""
import math, sys
from collections import deque
C = "/home/user/enomoto_solver/.miplib_cache/"
def read(f):
    sec = None; integ = False; rows = []; ty = {}; cols = {}; it = {}; obj = None; lo = {}; up = {}
    rng = set(); 
    for l in open(f):
        if l[0] not in " \t\n": sec = l.split()[0]; continue
        t = l.split()
        if not t: continue
        if sec == "ROWS":
            if t[0] == "N": obj = obj or t[1]
            else: rows.append(t[1]); ty[t[1]] = t[0]
        elif sec == "COLUMNS":
            if "'MARKER'" in l: integ = "'INTORG'" in l; continue
            if t[0] not in cols: cols[t[0]] = []; it[t[0]] = integ
            cols[t[0]] += [(t[i], float(t[i + 1])) for i in range(1, len(t) - 1, 2)]
        elif sec == "RANGES":
            rng.update(t[len(t) % 2::2])
        elif sec == "BOUNDS":
            k, c = t[0], t[2]; v = float(t[3]) if len(t) > 3 else 0.0
            if k in ("UP", "UI"): up[c] = v
            elif k in ("LO", "LI"): lo[c] = v
            elif k == "FX": lo[c] = up[c] = v
            elif k == "FR": lo[c], up[c] = -math.inf, math.inf
            elif k == "MI": lo[c] = -math.inf
            elif k == "BV": lo[c], up[c] = 0.0, 1.0; it[c] = True
    return rows, ty, cols, it, obj, lo, up, rng
def corr(x, y):
    n = len(x)
    def rk(v):
        o = sorted(range(n), key=v.__getitem__); r = [0.0] * n; i = 0
        while i < n:
            j = i
            while j + 1 < n and v[o[j + 1]] == v[o[i]]: j += 1
            for k in range(i, j + 1): r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    a, b = rk(x), rk(y); m = (n - 1) / 2; sa = sum((u - m) ** 2 for u in a); sb = sum((u - m) ** 2 for u in b)
    return abs(sum((u - m) * (w - m) for u, w in zip(a, b)) / math.sqrt(sa * sb)) if sa and sb else None
def run(p):
    A = read(f"{C}{p}.mps"); Q = read(f"{C}{p}__q3.mps"); rows, ty, cols, it, obj, lo, up, rng = Q
    names = [("c", c) for c in cols] + [("r", r) for r in rows]; idx = {v: k for k, v in enumerate(names)}; n = len(cols)
    adj = [[] for _ in names]; val = [[] for _ in names]; ob = {}
    for c, e in cols.items():
        for r, v in e:
            if r == obj: ob[c] = v
            elif r in ty: i, j = idx["r", r], idx["c", c]; adj[j].append(i); adj[i].append(j); val[i].append(v)
    lg = lambda d: math.floor(math.log2(d) + .5) if d else -1
    K = []
    for u, (t, x) in enumerate(names):
        if t == "c":
            l = lo.get(x, 0.0); h = up.get(x, math.inf); o = ob.get(x, 0.0)
            b = 0 if l == h else 1 if (l, h) == (0, 1) else 2 + 2 * (0 if l == 0 else 1 if l == -math.inf else 2) + (h == math.inf)
            K.append((int(it[x]), b, lg(len(adj[u])), 2 if o > 0 else int(o < 0)))
        else:
            v = val[u]; a = {abs(z) for z in v}; s = 2 * (2 if len(a) > 1 else int(a != {1.0})) + (len({z > 0 for z in v}) < 2)
            K.append((10 + (3 if x in rng and ty[x] != "E" else {"E": 0, "L": 1, "G": 2}[ty[x]]), 0, lg(len(v)), s))
    ks = {k: i for i, k in enumerate(sorted(set(K)))}; K = [ks[k] for k in K]
    def bfs(s):
        lv = {s: 0}; o = [s]
        for u in o:
            for w in sorted({w for w in adj[u] if w not in lv}, key=lambda w: (K[w], w)): lv[w] = lv[u] + 1; o.append(w)
        return o, lv
    seen = set(); comps = []
    for s in range(len(names)):
        if s in seen: continue
        o, _ = bfs(s); seen.update(o); st = min((u for u in o if u < n), key=lambda u: (len(adj[u]), u), default=s)
        for _ in range(2):
            o, lv = bfs(st); m = max(lv.values()); ns = min((u for u in o if lv[u] == m), key=lambda u: (u >= n, len(adj[u]), u))
            if ns == st: break
            st = ns
        o, _ = bfs(st); comps.append((-len(o), s, o))
    comps.sort(key=lambda c: c[:2]); kord = [u for c in comps for u in c[2]]
    aut = [idx["c", c] for c in A[2]] + [idx["r", r] for r in A[0]]
    def ranks(o):
        c = {}; r = [0] * len(names)
        for u in o: r[u] = c.get(K[u], 0); c[K[u]] = r[u] + 1
        return r
    RK = {"作": ranks(aut), "k": ranks(kord), "混": ranks(range(len(names)))}; out = [p]
    for t, r in RK.items():
        S = [[0, 0], [0, 0]]; G = {}
        for u in range(len(names)):
            g = {}
            for w in adj[u]: g.setdefault(K[w], []).append(r[w])
            for kk, v in g.items():
                v.sort(); d = [b - a for a, b in zip(v, v[1:])]; s = S[u < n]; s[1] += max(0, len(d) - 1); s[0] += sum(a != b for a, b in zip(d, d[1:]))
                if u >= n: G.setdefault((K[u], kk), []).append((r[u], sum(v) / len(v), len(v)))
        co = [(corr([x[0] for x in v], [x[1] for x in v]), sum(x[2] for x in v)) for v in G.values() if len(v) > 2]; co = [(c, w) for c, w in co if c is not None]
        out += [f"{t} 行内 {S[0][0]/max(1,S[0][1]):.2f} 列内 {S[1][0]/max(1,S[1][1]):.2f} 計 {(S[0][0]+S[1][0])/max(1,S[0][1]+S[1][1]):.4f} 対応 {sum(c*w for c,w in co)/max(1,sum(w for _,w in co)):.2f}"]
    by = {}
    for u in range(len(names)): by.setdefault(K[u], []).append(u)
    x = [(corr([RK["作"][u] for u in v], [RK["k"][u] for u in v]), len(v)) for v in by.values() if len(v) > 2]; tot = sum(w for _, w in x)
    adjn = 0
    for v in by.values():
        v.sort(key=RK["作"].__getitem__); adjn += sum(abs(RK["k"][a] - RK["k"][b]) == 1 for a, b in zip(v, v[1:]))
    out.append(f"順 {sum(c*w for c,w in x)/tot:.2f} 隣 {adjn/max(1,len(names)-len(by)):.2f}"); print(" | ".join(out), flush=True)
for p in sys.argv[1:]: run(p)
