"""手 c の一般の形 (T が行ごとに違ってよい、整数の係数の符号も問わない) を、近道の分離で LP に回す。python3 pesp_gen.py MPS [回数] [out.mps]
弧: 非零 3 本の行 (連続 2 本 +α・−α、整数 1 本 β)。α で割って x_h − x_t + T s z ∈ [l, u] (T = |β|/α、s = 符号)。下側から弧 (t→h, l, s z)、上側から弧 (h→t, −u, −s z)。
T ごとに別のグラフ。分離 (近道): y* を重みにした向きなしの最短路で、弧 a の両端を結ぶ道を閉じ、δ を計算して破れを見る。厳密ではない。"""
import os, sys, time, collections, numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra
from lib import *
m = read(sys.argv[1]); R = int(sys.argv[2]) if len(sys.argv) > 2 else 15; A = m['A'].tocsr(); I = m['I']; n = len(m['c'])
ANYV = os.environ.get('ANYV') == '1'
G = collections.defaultdict(list)   # T -> [(t, h, z, s, l)]
for i in range(A.shape[0]):
    s_, e = A.indptr[i:i+2]
    if e - s_ != 3: continue
    js, vs = A.indices[s_:e], A.data[s_:e]; c = [k for k in range(3) if not I[js[k]]]; zz = [k for k in range(3) if I[js[k]]]
    if ANYV and len(c) < 2:   # 時刻の列が整数でもよい: 係数 +α と −α の 2 本と、それ以外の整数 1 本
        pr = [(a, b) for a in range(3) for b in range(3) if a < b and vs[a] == -vs[b]]
        if len(pr) != 1: continue
        c = list(pr[0]); zz = [k for k in range(3) if k not in c]
        if not I[js[zz[0]]] or abs(vs[zz[0]]) == abs(vs[c[0]]): continue
    if len(c) != 2 or len(zz) != 1 or vs[c[0]] != -vs[c[1]]: continue
    al = abs(vs[c[0]]); hd = js[c[0]] if vs[c[0]] > 0 else js[c[1]]; tl = js[c[1]] if vs[c[0]] > 0 else js[c[0]]; z = js[zz[0]]; T = abs(vs[zz[0]]) / al; sg = 1.0 if vs[zz[0]] > 0 else -1.0
    if m['rl'][i] > -INF: G[T].append((tl, hd, z, sg, m['rl'][i] / al))
    if m['ru'][i] < INF: G[T].append((hd, tl, z, -sg, -m['ru'][i] / al))
print('T ごとの弧', {T: len(a) for T, a in G.items()})
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); q = dict(m); q['I'] = np.zeros(n, bool); h.passModel(toh(q)); h.run(); v0 = h.getInfo().objective_function_value; print('LP', v0, flush=True)
t0 = time.time(); tot = 0; seen = set()
for rd in range(R):
    x = np.array(h.getSolution().col_value); cuts = []
    for T, arcs in G.items():
        if len(arcs) < 2: continue
        nodes = sorted({a[0] for a in arcs} | {a[1] for a in arcs}); nid = {v: k for k, v in enumerate(nodes)}; N = len(nodes)
        y = np.array([max(0.0, x[hh] - x[t] + T * s * x[z] - l) for t, hh, z, s, l in arcs])
        best = {}
        for a, (t, hh, z, s, l) in enumerate(arcs):
            k = (min(nid[t], nid[hh]), max(nid[t], nid[hh]))
            if k not in best or y[a] < y[best[k]]: best[k] = a
        r_, c_, w_ = [], [], []
        for (i1, i2), a in best.items(): r_ += [i1, i2]; c_ += [i2, i1]; w_ += [y[a] + 1e-9] * 2
        M = sp.csr_matrix((w_, (r_, c_)), shape=(N, N))
        src = sorted({nid[arcs[a][1]] for a in range(len(arcs))})
        if N * len(src) > 4e7: src = src[:int(4e7 // N)]
        D, P = dijkstra(M, indices=src, return_predecessors=True); si = {v: k for k, v in enumerate(src)}
        for a, (t, hh, z, s, l) in enumerate(arcs):
            u0, v0_ = nid[hh], nid[t]
            if u0 not in si or not np.isfinite(D[si[u0], v0_]) or D[si[u0], v0_] + y[a] > T * T / 4: continue
            # 道 h → t をたどる (向きなしの辺ごとに一番軽い弧で、向きは通る向きで前向き・後ろ向き)
            path = []; cur = v0_
            while cur != u0:
                pr = P[si[u0], cur]
                if pr < 0: path = None; break
                b = best[(min(pr, cur), max(pr, cur))]; path.append((b, +1 if nid[arcs[b][0]] == pr else -1)); cur = pr
            if path is None: continue
            walk = [(a, +1)] + path; L = sum(sg * arcs[b][4] for b, sg in walk); d = (-L) % T
            if d < 1e-9 or T - d < 1e-9: continue
            lhs = sum(((T - d) if sg > 0 else d) * y[b] for b, sg in walk)
            if lhs < d * (T - d) * (1 - 1e-6) - 1e-6:
                key = (T, tuple(sorted(walk)))
                if key in seen: continue
                seen.add(key); coef = collections.defaultdict(float); rhs = d * (T - d)
                for b, sg in walk:
                    t, hh, z, s, l = arcs[b]; f = (T - d) if sg > 0 else d; coef[hh] += f; coef[t] -= f; coef[z] += f * T * s; rhs += f * l
                cuts.append((lhs - d * (T - d), rhs, coef))
    if not cuts: print('round', rd, '破れなし'); break
    cuts.sort(key=lambda c: c[0])
    for _, rhs, coef in cuts[:500]:
        ks = [k for k, v in coef.items() if abs(v) > 1e-12]; h.addRow(rhs, INF, len(ks), np.array(ks, np.int32), np.array([coef[k] for k in ks]))
    tot += min(500, len(cuts)); h.run(); v = h.getInfo().objective_function_value
    print(f'round {rd} 破れ {len(cuts)} 足した計 {tot} LP {v:.6g} ({time.time()-t0:.1f}s)', flush=True)
    if abs(v - v0) < 1e-9 * max(1, abs(v0)) and rd > 3: pass
if len(sys.argv) > 3:
    lpx = h.getLp(); q2 = dict(m); q2['A'] = sp.csc_matrix((np.array(lpx.a_matrix_.value_), np.array(lpx.a_matrix_.index_), np.array(lpx.a_matrix_.start_)), shape=(lpx.num_row_, lpx.num_col_)); q2['rl'] = np.array(lpx.row_lower_); q2['ru'] = np.array(lpx.row_upper_); q2['rn'] = None; write(q2, sys.argv[3]); print('wrote')
