"""符号の列の分解: 整数列 I が、集合分割 (Σx=1) の列で I = Σ a_k x_k と 2 通り以上に書かれているとき、値ごとに Σ_{a=v} x = Σ_{a=v} y を足す (片方にしかない値の列は 0 に固定)。
python3 codesplit.py 問題 出力.mps"""
import sys, collections, numpy as np
from mlib import *
p, out = sys.argv[1:3]; h = load(p); a = arrays(h); R = rows_of(a)
isb = (a["integ"] == 1) & (a["lb"] >= 0) & (a["ub"] <= 1)
part = collections.defaultdict(list)
for i, (c, v) in enumerate(R):
    if a["rl"][i] == a["ru"][i] == 1 and np.all(v == 1) and isb[c].all():
        for j in c: part[j].append(i)
D = collections.defaultdict(list)
for i, (c, v) in enumerate(R):
    if a["rl"][i] != a["ru"][i]: continue
    k = np.where(~isb[c])[0]
    if len(k) != 1: continue
    k = k[0]; o = np.delete(np.arange(len(c)), k)
    if not len(o): continue
    s = set(part[c[o[0]]])
    for j in c[o]: s &= set(part[j])
    if not s: continue
    q = min(s); w = dict(zip(c[o].tolist(), (-v[o] / v[k]).tolist())); b = a["rl"][i] / v[k]
    g = collections.defaultdict(list)
    for j in R[q][0].tolist(): g[round(b + w.get(j, 0.0), 6)].append(j)
    D[c[k]].append((i, q, g))
nr = nz = nf = nl = 0; fix = set()
for I, L in D.items():
    if len(L) < 2: continue
    nl += 1; vals = set(L[0][2])
    for _, _, g in L[1:]: vals &= set(g)
    for _, _, g in L:
        for v, J in g.items():
            if v not in vals: fix |= set(J)
    g0 = L[0][2]
    for _, _, g in L[1:]:
        for v in sorted(vals):
            J = g0[v]; K = g[v]
            h.addRow(0.0, 0.0, len(J) + len(K), np.array(J + K, dtype=np.int32), np.array([1.0] * len(J) + [-1.0] * len(K))); nr += 1; nz += len(J) + len(K)
for j in fix: h.changeColBounds(int(j), 0.0, 0.0)
print(p, "符号の列 (2 通り以上)", nl, "/ 1 通りだけ", len(D) - nl, "足した行", nr, "非零", nz, "0 に固定", len(fix), flush=True)
h.writeModel(out)
print("LP 元", lpval(load(p)), flush=True); print("LP 分解", lpval(h), flush=True)
