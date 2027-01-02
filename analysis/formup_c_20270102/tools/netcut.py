"""網の切り口の行 (問題名は使わない)。手 k (隠れたナップサック、点 1 つ・枝ごとの置き換え) を、点の集合と、品種をまたぐ容量の行に広げたもの。
 容量の行: Σ_{f∈F} a_f f ≤ C + Σ_k u_k x_k (a > 0、f ≥ 0、x は下限 0 の整数、u > 0、C ≥ 0)
 つり合いの行: 列がみな流れ (下限 0) で、行を ±1 倍すると、どの流れもつり合いの行 2 本までに逆の符号で出る
 点の集合 S と、品種ごとの向きを決めてつり合いの行を足すと Σ (S へ入る流れ) − Σ (出る流れ) ≥ D。入る流れを容量の行で押さえて Σ_k w_k x_k ≥ b、切り詰めて Σ min(w_k, b) x_k ≥ b
python3 netcut.py 入力.mps 出力.mps [hull=辺の本数の上限] [f] [max=点の数の上限]"""
import sys, collections, math, time, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "presgap_20270102/tools"))
from lib import *


class Net: pass


def detect(m):
    """容量の行と、つり合いの行 (符号つき)・品種・点を見つける"""
    A = m['A'].tocsr(); AC = m['A']; n = A.shape[1]; lb, ub, rl, ru, I = m['lb'], m['ub'], m['rl'], m['ru'], m['I']; B = I & (ub <= 1) & (lb >= 0)
    N = Net(); N.cap = {}; N.of = {}; cand = []
    for i in range(A.shape[0]):
        s, e = A.indptr[i:i + 2]; j = A.indices[s:e]; v = A.data[s:e]
        if len(j) < 2: continue
        for g, r in ((1, ru[i]), (-1, -rl[i])):
            if not np.isfinite(r) or r < -1e-9 or abs(r) > 1e15: continue
            w = g * v; neg = w < 0
            if not neg.any() or neg.all() or not (I[j[neg]].all() and (lb[j[neg]] == 0).all()): continue
            P = j[~neg]
            if B[P].any() or not (lb[P] >= 0).all(): continue
            N.cap[i] = ({int(a): float(b) for a, b in zip(P, w[~neg])}, {int(a): float(-b) for a, b in zip(j[neg], w[neg])}, max(0., float(r)))
        if not B[j].any() and (lb[j] >= 0).all() and np.ptp(abs(v)) <= 1e-9 * abs(v[0]): cand.append(i)
    for i, (F, _, _) in N.cap.items():
        for f in F:
            if f not in N.of or len(F) > len(N.cap[N.of[f]][0]): N.of[f] = i
    # つり合いの行: 流れの列を 1 本以上含む行を、符号をそろえながら広げる
    cand = [i for i in cand if i not in N.cap and any(int(j) in N.of for j in A.indices[A.indptr[i]:A.indptr[i + 1]])]; cs = set(cand)
    N.sg = {}; N.comp = {}; use = collections.defaultdict(dict); nc = 0
    for i0 in sorted(cand, key=lambda i: (rl[i] != ru[i], A.indptr[i + 1] - A.indptr[i], i)):
        if i0 in N.sg: continue
        q = [i0]; fresh = True
        while q:
            i = q.pop()
            if i in N.sg: continue
            s, e = A.indptr[i:i + 2]; j = A.indices[s:e]; v = A.data[s:e] / abs(A.data[s]); ok = None
            for g in (1, -1):
                if all(len(use[c]) < 2 and all(x == -g * np.sign(a) for x in use[c].values()) for c, a in zip(j, v)): ok = g; break
            if ok is None: continue
            N.sg[i] = ok / abs(A.data[s]); N.comp[i] = nc
            for c, a in zip(j, v): use[c][i] = ok * np.sign(a)
            for c in j:
                if int(c) in N.of or ub[c] > 0: q += [int(r) for r in AC.indices[AC.indptr[c]:AC.indptr[c + 1]] if r in cs and r not in N.sg]
        nc += 1
    # 点: 品種が違っても、かかる容量の行の組が一番よく合うものを同じ点に
    inc = {i: frozenset(N.of[int(j)] for j in A.indices[A.indptr[i]:A.indptr[i + 1]] if int(j) in N.of) for i in N.sg}
    sz = collections.Counter(N.comp.values()); nodes = []; wh = collections.defaultdict(set)
    for i in sorted(N.sg, key=lambda i: (-sz[N.comp[i]], N.comp[i], i)):
        c = collections.Counter(k for r in inc[i] for k in wh[r] if all(N.comp[x] != N.comp[i] for x in nodes[k][0]))
        b = max(c, key=lambda k: (c[k] / len(nodes[k][1] | inc[i]), -k), default=None)
        if b is not None and c[b] >= .5 * len(nodes[b][1] | inc[i]): nodes[b][0].append(i); nodes[b][1] |= inc[i]
        else: b = len(nodes); nodes.append([[i], set(inc[i])])
        for r in inc[i]: wh[r].add(b)
    N.nodes = [x[0] for x in nodes]; N.adj = [set() for _ in nodes]
    at = {i: k for k, x in enumerate(N.nodes) for i in x}
    for c, d in use.items():
        ks = {at[i] for i in d}
        for a in ks: N.adj[a] |= ks - {a}
    N.use = use; N.A = A; N.m = m; N.nc = nc; return N


def base(N, S, mode):
    """点の集合 S の足し合わせ。mode: +1 入る向き、-1 出る向き、0 品種ごとに需要の符号で選ぶ → ({整数の列: 容量}, b) か None"""
    A, m = N.A, N.m; by = collections.defaultdict(list)
    for k in S:
        for i in N.nodes[k]: by[N.comp[i]].append(i)
    tot = 0.; flow = collections.Counter()
    for c, R in by.items():
        best = None
        for g in ((1, -1) if mode == 0 else (mode,)):
            d = 0.; ok = True
            for i in R:
                s = g * N.sg[i]; r = (m['rl'][i] if s > 0 else m['ru'][i])
                if not np.isfinite(r) or abs(r) > 1e15: ok = False; break
                d += s * r
            if ok and (best is None or d > best[0]): best = (d, g)
        if best is None or best[0] <= 1e-9: continue
        d, g = best; row = collections.Counter()
        for i in R:
            for j, v in zip(A.indices[A.indptr[i]:A.indptr[i + 1]], A.data[A.indptr[i]:A.indptr[i + 1]]): row[int(j)] += g * N.sg[i] * v
        bad = False; fl = {}
        for j, v in row.items():
            if v <= 1e-12: continue            # 出る流れは 0 以上なので落とす
            if j in N.of: fl[j] = v
            elif np.isfinite(m['ub'][j]) and m['ub'][j] < 1e15: d -= v * m['ub'][j]
            else: bad = True
        if bad or d <= 1e-9: continue
        tot += d; flow.update(fl)
    w = collections.Counter(); g = collections.defaultdict(float)
    for j, v in flow.items(): r = N.of[j]; g[r] = max(g[r], v / N.cap[r][0][j])
    for r, t in g.items():
        tot -= t * N.cap[r][2]
        for x, u in N.cap[r][1].items(): w[x] += t * u
    return (w, tot, tuple(sorted(g))) if tot > 1e-9 and w else None


def hullrow(N, w, b, rows, x, lim):
    """辺 (容量の行) ごとの 0-1 の段を高々 1 つ選ぶ (Σ x ≤ 1 の行があるとき) 点の上で、一番破れる単調な行"""
    from scipy.optimize import linprog
    L = []
    for r in rows:
        q = [k for k in N.cap[r][1] if N.m['ub'][k] <= 1]
        if len(q) != len(N.cap[r][1]) or (len(q) > 1 and frozenset(q) not in N.gub): return None
        L.append(sorted(q, key=lambda k: w[k]))
    tot = 1
    for q in L: tot *= len(q) + 1
    if len(L) > lim or tot > 20000: return None
    J = [k for q in L for k in q]; off = np.cumsum([0] + [len(q) for q in L]); P = []
    for c in itertools.product(*[range(len(q) + 1) for q in L]):
        u = [w[q[i - 1]] if i else 0. for q, i in zip(L, c)]; t = sum(u)
        if t >= b * (1 - 1e-9) and all(i == 0 or t - a + (w[q[i - 2]] if i > 1 else 0) < b * (1 - 1e-9) for q, i, a in zip(L, c, u)):
            v = np.zeros(len(J)); v[[off[h] + i - 1 for h, i in enumerate(c) if i]] = 1; P.append(v)
    if not P: return None
    G = []
    for h, q in enumerate(L):
        for i in range(len(q) - 1): g = np.zeros(len(J)); g[off[h] + i] = 1; g[off[h] + i + 1] = -1; G.append(g)
    M = -np.array(P); r = linprog([x[k] for k in J], A_ub=np.vstack([M] + ([np.array(G)] if G else [])), b_ub=np.r_[-np.ones(len(P)), np.zeros(len(G))], bounds=(0, 1), method='highs')
    return {k: float(a) for k, a in zip(J, r.x) if a > 1e-9} if r.status == 0 else None


def run(m, hull=0, fsplit=False, smax=10 ** 9, tl=60, log=print):
    t0 = time.time(); N = detect(m); A = N.A; n = A.shape[1]
    log('容量の行', len(N.cap), '流れ', len(N.of), 'つり合いの行', len(N.sg), '品種', N.nc, '点', len(N.nodes), '秒', round(time.time() - t0, 2))
    if not N.sg or not N.cap: return None
    N.gub = set()
    for i in range(A.shape[0]):
        j = A.indices[A.indptr[i]:A.indptr[i + 1]]; v = A.data[A.indptr[i]:A.indptr[i + 1]]
        if len(j) < 9 and m['I'][j].all() and ((v == 1).all() and m['ru'][i] == 1 or (v == -1).all() and m['rl'][i] == -1): N.gub.add(frozenset(map(int, j)))
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('time_limit', float(tl)); q = dict(m); q['I'] = np.zeros(n, bool); h.passModel(toh(q)); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: log('LP が終わらない'); return None
    z0 = z = h.getInfo().objective_function_value; out = {}; t1 = time.time(); trace = []; sgn = -1 if m.get('sense') == highspy.ObjSense.kMaximize else 1
    def add(r, b=1.):
        s = max(r.values()); key = tuple(sorted((k, round(v / s, 9)) for k, v in r.items()))
        if key in out: return 0
        out[key] = (r, b); h.addRow(b - 1e-9 * max(1, abs(b)), INF, len(r), np.fromiter(r, np.int32), np.array([r[k] for k in r], float)); return 1
    if fsplit:   # 品種ごと: f ≤ Σ min(u, 総需要) x
        sup = collections.Counter(); dm = collections.Counter(); inexact = set()
        for i, s in N.sg.items():
            if m['rl'][i] != m['ru'][i]: inexact.add(N.comp[i])
            else: d = s * m['rl'][i]; (sup if d > 0 else dm)[N.comp[i]] += abs(d)
        fc = {}
        for c, d in N.use.items():
            if len(d) == 2 and c in N.of: fc[c] = N.comp[next(iter(d))]
    for it in range(60):
        x = np.array(h.getSolution().col_value); new = 0; seen = set()
        if fsplit:
            g = collections.defaultdict(list)
            for c, k in fc.items():
                if k not in inexact and x[c] > 1e-9: g[N.of[c], k].append(c)
            for (r, k), L in g.items():
                F, Q, C = N.cap[r]; D0 = max(sup[k], dm[k]); L = [c for c in L]
                if C or D0 <= 0 or m['ub'][L].max() < 0: continue
                # 閉路のない流れに限れば f ≤ 総需要。費用 ≥ 0 のとき最適解を 1 つ残す
                c = max(L, key=lambda c: x[c]); a = F[c]; row = {q: min(u / a, D0) for q, u in Q.items()}; v = x[c] - sum(row[q] * x[q] for q in row)
                if v > 1e-6 * max(1, D0) and m['c'][c] >= 0: row[c] = -1.; new += add(row, 0.)
        for k0 in range(len(N.nodes)):
            T = {k0}
            while True:
                fs = frozenset(T)
                if fs in seen: break
                seen.add(fs); val = math.inf
                for mode in (0, 1, -1):
                    b = base(N, T, mode)
                    if not b: continue
                    w, d, rows = b; r = {k: min(v, d) / d for k, v in w.items()}; a = sum(v * x[k] for k, v in r.items()); val = min(val, a)
                    if a < 1 - 1e-4: new += add(r)
                    if hull and a < 1.3:
                        r = hullrow(N, w, d, rows, x, hull)
                        if r and sum(v * x[k] for k, v in r.items()) < 1 - 1e-4: new += add(r)
                if len(T) >= min(smax, len(N.nodes) // 2) or time.time() - t1 > tl: break
                C = sorted(set().union(*(N.adj[k] for k in T)) - T)
                if not C: break
                def score(k):
                    return min((sum(min(v, b[1]) * x[j] for j, v in b[0].items()) / b[1] for b in (base(N, T | {k}, g) for g in (0, 1, -1)) if b), default=math.inf)
                sc = [(score(k), k) for k in C]; v, k = min(sc)
                if v == math.inf: break
                T |= {k}
        if not new: break
        h.run(); z2 = h.getInfo().objective_function_value; trace.append((new, round(z2, 4)));
        if abs(z2 - z) < 1e-5 * max(1, abs(z2)) or time.time() - t1 > tl: z = z2; break
        z = z2
    log('LP', z0, '→', z, '行', len(out), '回', len(trace), '秒', round(time.time() - t1, 1))
    if not out: return None
    rv = np.array(h.getSolution().row_value); l = h.getLp(); rl = np.array(l.row_lower_); k0 = A.shape[0]; K = [i for i in range(k0, l.num_row_) if rv[i] <= rl[i] + 1e-6 * (1 + abs(rl[i]))]
    f = froml(l)['A'].tocsr(); w = dict(m); w['A'] = sp.vstack([A, f[K]]).tocsc(); w['rl'] = np.r_[m['rl'], rl[K]]; w['ru'] = np.r_[m['ru'], np.full(len(K), INF)]; w['rn'] = list(m['rn']) + [f'zc{i}' for i in range(len(K))]
    w['info'] = dict(lp0=z0, lp1=z, rows=len(K), all=len(out), sec=round(time.time() - t1, 1)); return w


if __name__ == '__main__':
    O = dict(a.split('=') if '=' in a else (a, 1) for a in sys.argv[3:]); m = read(sys.argv[1]); w = run(m, int(O.get('hull', 0)), 'f' in O, int(O.get('max', 10 ** 9)))
    if w: write(w, sys.argv[2]); print(w['info'])
