"""周期の行の閉路のカット (change-cycle) を LP で回して、根の LP がどこまで上がるかを見る。python3 pesp_cc.py MPS [回数] [SOL]
検出 (問題名によらない): 行に連続の列が 2 本 (係数 +1 と −1) と整数の列が 1 本 (係数 T、全行で同じ T) だけ。
弧 a = (尾 t, 頭 h, 整数 z): x_a = v_h − v_t + T z_a ∈ [l_a, u_a]。閉じた道 C で Σσ x ≡ 0 (mod T)。
y_a = x_a − l_a、L = Σσ l、δ = (−L) mod T (0 < δ < T) のとき (T−δ) Σ_{C+} y + δ Σ_{C−} y ≥ δ (T−δ)。
分離: δ ごとに (点, 余り) の層のグラフで最短路 (前向きの重み (T−δ) y*、後ろ向き δ y*、余りは l の和 mod T)。閉じた道全体で厳密。"""
import sys, gzip, time, numpy as np, scipy.sparse as sp, collections
from scipy.sparse.csgraph import dijkstra
from lib import *
m = read(sys.argv[1]); ROUNDS = int(sys.argv[2]) if len(sys.argv) > 2 else 30
A = m['A'].tocsr(); I = m['I']; n = len(m['c'])
arcs = {}; T = None
for i in range(A.shape[0]):
    s, e = A.indptr[i:i+2]; js, vs = A.indices[s:e], A.data[s:e]
    C = [(j, v) for j, v in zip(js, vs) if not I[j]]; Z = [(j, v) for j, v in zip(js, vs) if I[j]]
    if len(C) != 2 or len(Z) != 1 or sorted(v for _, v in C) != [-1, 1]: continue
    if T is None: T = Z[0][1]
    if Z[0][1] != T: continue
    hd = [j for j, v in C if v == 1][0]; tl = [j for j, v in C if v == -1][0]; key = (tl, hd, Z[0][0])
    a = arcs.setdefault(key, [-INF, INF]); a[0] = max(a[0], m['rl'][i]); a[1] = min(a[1], m['ru'][i])
arcs = [(t, h, z, l, u) for (t, h, z), (l, u) in arcs.items() if l > -INF]
Ti = int(round(T)); assert abs(T - Ti) < 1e-12
print('T', T, 'arcs', len(arcs))
nodes = sorted({t for t, *_ in arcs} | {h for _, h, *_ in arcs}); nid = {v: k for k, v in enumerate(nodes)}; N = len(nodes)
lmod = [int(round(l)) % Ti for *_, l, u in arcs]; assert all(abs(l - round(l)) < 1e-9 for *_, l, u in arcs)
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
q = dict(m); q['I'] = np.zeros(n, bool); h.passModel(toh(q)); h.run(); base = h.getInfo().objective_function_value
print('LP', base); t0 = time.time(); ncut = 0
for rd in range(ROUNDS):
    x = np.array(h.getSolution().col_value)
    y = np.array([x[hh] - x[t] + T * x[z] - l for t, hh, z, l, u in arcs]); y = np.maximum(y, 0)
    cuts = {}
    for d in range(1, Ti):
        # 状態 (点, 余り) = k*Ti + r。前向き: 余り r → r + l_a、後ろ向き: r → r − l_a
        src, dst, w, lab = [], [], [], []
        for a, (t, hh, z, l, u) in enumerate(arcs):
            for r in range(Ti):
                src.append(nid[t] * Ti + r); dst.append(nid[hh] * Ti + (r + lmod[a]) % Ti); w.append((Ti - d) * y[a] + 1e-9); lab.append(a + 1)
                src.append(nid[hh] * Ti + r); dst.append(nid[t] * Ti + (r - lmod[a]) % Ti); w.append(d * y[a] + 1e-9); lab.append(-(a + 1))
        src, dst, w, lab = map(np.array, (src, dst, w, lab)); o = np.lexsort((w, dst, src)); src, dst, w, lab = src[o], dst[o], w[o], lab[o]
        keep = np.ones(len(src), bool); keep[1:] = (src[1:] != src[:-1]) | (dst[1:] != dst[:-1]); src, dst, w, lab = src[keep], dst[keep], w[keep], lab[keep]
        G = sp.csr_matrix((w, (src, dst)), shape=(N * Ti, N * Ti)); L = {(a, b): c for a, b, c in zip(src, dst, lab)}
        # 目標の余り: Σσ l ≡ −δ
        D, P = dijkstra(G, indices=np.arange(N) * Ti, return_predecessors=True)
        tgt = np.arange(N) * Ti + (-d) % Ti
        val = D[np.arange(N), tgt]
        for k in np.argsort(val)[:5]:
            if val[k] >= d * (Ti - d) * (1 - 1e-6) - 1e-6: break
            path = []; cur = tgt[k]
            while cur != k * Ti and cur >= 0: pr = P[k, cur]; path.append(L[(pr, cur)]); cur = pr
            key = tuple(sorted(path))
            if key not in cuts: cuts[key] = (d, val[k])
    if not cuts: print('round', rd, 'no violated'); break
    rows = []
    for path, (d, v) in cuts.items():
        coef = collections.defaultdict(float); rhs = d * (Ti - d)
        for s in path:
            a = abs(s) - 1; t, hh, z, l, u = arcs[a]; f = (Ti - d) if s > 0 else d
            coef[hh] += f; coef[t] -= f; coef[z] += f * T; rhs += f * l
        rows.append((rhs, coef))
    for rhs, coef in rows:
        ks = [k for k, v in coef.items() if v != 0]; h.addRow(rhs, INF, len(ks), np.array(ks, np.int32), np.array([coef[k] for k in ks]))
    ncut += len(rows); h.run(); v = h.getInfo().objective_function_value
    print(f'round {rd} cuts {len(rows)} total {ncut} LP {v:.4f} ({time.time()-t0:.1f}s)', flush=True)
if len(sys.argv) > 4:
    allr = list(zip(*[(r, c) for r, c in ALL])) if False else None
    q2 = dict(m); lpx = h.getLp(); q2['A'] = sp.csc_matrix((np.array(lpx.a_matrix_.value_), np.array(lpx.a_matrix_.index_), np.array(lpx.a_matrix_.start_)), shape=(lpx.num_row_, lpx.num_col_)); q2['rl'] = np.array(lpx.row_lower_); q2['ru'] = np.array(lpx.row_upper_); q2['rn'] = None; write(q2, sys.argv[4]); print('wrote', sys.argv[4])
if len(sys.argv) > 3:
    sol = {a[0]: float(a[1]) for a in (l.split() for l in gzip.open(sys.argv[3], 'rt')) if len(a) >= 2 and a[0][0] != '='}
    xs = np.array([sol.get(c, 0.0) for c in m['cn']]); lp = h.getLp(); Am = sp.csc_matrix((np.array(lp.a_matrix_.value_), np.array(lp.a_matrix_.index_), np.array(lp.a_matrix_.start_)), shape=(lp.num_row_, lp.num_col_))
    r = Am @ xs; print('最適解の破れの最大', max(0, np.max(np.array(lp.row_lower_) - r)), np.max(r - np.array(lp.row_upper_)))
