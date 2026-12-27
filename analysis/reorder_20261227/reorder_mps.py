"""MPS の行と列を、中身 (構造と値) だけから決めた順に並べ直した、数学的に同じ問題を書く (利用者の案の見込み、2026-12-27)。

使い方: python3 -I reorder_mps.py 元.mps 先.mps [方法 (既定 rcm)]
- 名前と元の順は使わない (元の順に頼ると、並べ替えた入力では違う順になる)。使うのは次の中身だけ。
  - 列: 整数か、目的の係数、上下限、次数。行: 型、右辺、範囲、次数。
  - 色分けの繰り返し (Weisfeiler–Lehman 型) で、隣の色と係数の組を足した色にする。区別のつかない列だけが同点で残る。
- rcm: 行と列の 2 部グラフの逆 Cuthill–McKee。
- rp: 同じ BFS で、始点と隣の順をページランクの点の大きい順にした形 (同点は色。逆にしない)。
  - 成分ごとに、(次数, 色) の小さい列から 2 回の BFS で端に近い始点を選ぶ。
  - BFS で隣を並べる順は (次数, 色)。成分どうしは (大きさの大きい順, 始点の色)。
- 目的の行は先頭のまま、整数の列は 1 列ずつ MARKER で囲み、RHS・BOUNDS などはそのまま写す (permute_mps.py と同じ作り)。
- 色が同じで残った同点は入力の順になる。これだけが入力の並びに依る部分で、数は標準エラーに出す。
"""
import os, sys, time
from collections import deque
src, dst = sys.argv[1], sys.argv[2]; meth = sys.argv[3] if len(sys.argv) > 3 else "rcm"
t0 = time.time()
head, rows, obj, cols, colorder, tail, nrows = [], [], None, {}, [], [], []
sec = None; integ = False
rhs, rng, lo, up = {}, {}, {}, {}
with open(src) as f:
    for line in f:
        if line[:1] not in (' ', '\t') and line.strip():
            sec = line.split()[0]
            if sec not in ('ROWS', 'COLUMNS'):
                (head if not rows and not cols else tail).append(line)
            continue
        if not line.strip():
            continue
        t = line.split()
        if sec == 'ROWS':
            if t[0] == 'N' and obj is None: obj = (t[0], t[1])
            elif t[0] != 'N': rows.append((t[0], t[1]))
            else: nrows.append((t[0], t[1]))  # 2 本目からの N 行は順の決め方に使わず、行の最後に写す
        elif sec == 'COLUMNS':
            if "'MARKER'" in line:
                integ = "'INTORG'" in line; continue
            c = t[0]
            if c not in cols: cols[c] = [integ, []]; colorder.append(c)
            for i in range(1, len(t) - 1, 2): cols[c][1].append((t[i], t[i + 1]))
        else:
            (head if not rows and not cols else tail).append(line)
            if sec in ('RHS', 'RANGES'):
                st = len(t) % 2
                for i in range(st, len(t) - 1, 2): (rhs if sec == 'RHS' else rng)[t[i]] = float(t[i + 1])
            elif sec == 'BOUNDS':
                ty, c = t[0], t[2]; v = float(t[3]) if len(t) > 3 else 0.0
                if ty in ('UP', 'UI'): up[c] = v
                elif ty in ('LO', 'LI'): lo[c] = v
                elif ty == 'FX': lo[c] = up[c] = v
                elif ty == 'FR': lo[c], up[c] = -1e300, 1e300
                elif ty == 'MI': lo[c] = -1e300
                elif ty == 'PL': up[c] = 1e300
                elif ty == 'BV': lo[c], up[c] = 0.0, 1.0
TY = {'E': 0, 'L': 1, 'G': 2}
on = obj[1]; ri = {r: k for k, (_, r) in enumerate(rows)}; ci = {c: k for k, c in enumerate(colorder)}
nr, nc = len(rows), len(colorder)
cadj = [[] for _ in range(nc)]; radj = [[] for _ in range(nr)]; cobj = [0.0] * nc
for j, c in enumerate(colorder):
    for r, v in cols[c][1]:
        if r == on: cobj[j] = float(v)
        elif r in ri: i = ri[r]; cadj[j].append((i, float(v))); radj[i].append((j, float(v)))
cc = [hash((cols[c][0], cobj[j], lo.get(c, 0.0), up.get(c, 1.0 if cols[c][0] and c not in up else 1e300), len(cadj[j]))) for j, c in enumerate(colorder)]
rc = [hash((TY[ty], rhs.get(r, 0.0), rng.get(r, 0.0), len(radj[i]))) for i, (ty, r) in enumerate(rows)]
ncls = -1; rounds = 0
while rounds < 10:
    k = len(set(cc)) + len(set(rc))
    if k == ncls: break
    ncls = k; rounds += 1
    cc2 = [hash((cc[j], tuple(sorted((rc[i], v) for i, v in cadj[j])))) for j in range(nc)]
    rc2 = [hash((rc[i], tuple(sorted((cc[j], v) for j, v in radj[i])))) for i in range(nr)]
    cc, rc = cc2, rc2
# 2 部グラフ: 列 0..nc-1、行 nc..nc+nr-1
deg = [len(a) for a in cadj] + [len(a) for a in radj]; col = cc + rc
key = lambda u: (deg[u], col[u])
if meth == "rp":
    # rp: 始点と隣の順を、行と列の 2 部グラフの出発点つきページランクの点 (prank.py と同じ式、戻る確率 0.15) の大きい順に。同点は色で崩す。
    # 始点は成分の中で点の最大の列 (端を探さない)。並びは逆にしない (点の大きい列が前に来る)
    import numpy as np
    INF = float("inf")
    L = np.array([lo.get(c, 0.0) for c in colorder]); U = np.array([up.get(c, INF) for c in colorder])
    W = U - L; fin = np.isfinite(W); wmax = W[fin].max() if fin.any() and W[fin].max() > 0 else 1.0
    W = np.maximum(np.where(fin, W, wmax), 0.0)
    RR = np.array([i for j in range(nc) for i, _ in cadj[j]], dtype=np.int64); CC = np.array([j for j in range(nc) for _ in cadj[j]], dtype=np.int64)
    AA = np.abs(np.array([v for j in range(nc) for _, v in cadj[j]], dtype=float))
    E = AA * W[CC] if len(CC) else AA
    rs = np.bincount(RR, weights=E, minlength=nr) if nr else np.zeros(0)
    wgt = np.where(rs[RR] > 0, E / np.where(rs[RR] > 0, rs[RR], 1.0), 0.0) if len(RR) else E
    cs_ = np.bincount(CC, weights=wgt, minlength=nc)
    cw = np.abs(np.array(cobj)) * W
    pers = cw / cw.sum() if cw.sum() > 0 else np.full(nc, 1.0 / max(nc, 1))
    pr = pers.copy(); rv = np.zeros(nr)
    for _ in range(200):
        out = np.where(cs_ > 0, pr / np.where(cs_ > 0, cs_, 1.0), 0.0)
        rv = np.bincount(RR, weights=wgt * out[CC], minlength=nr)
        q = np.bincount(CC, weights=wgt * rv[RR], minlength=nc)
        dead = pr[cs_ <= 0].sum()
        q = 0.85 * q + (0.15 + 0.85 * dead) * pers
        q /= q.sum()
        if np.abs(q - pr).sum() < 1e-12: pr = q; break
        pr = q
    score = list(pr) + list(rv / max(rv.sum(), 1e-300))
    key = lambda u: (-score[u], col[u])
nb = lambda u: [nc + i for i, _ in cadj[u]] if u < nc else [j for j, _ in radj[u - nc]]
seen = [False] * (nc + nr)
def bfs(s, mark):
    lv = {s: 0}; q = deque([s]); out = [s]
    while q:
        u = q.popleft()
        for w in sorted((w for w in nb(u) if w not in lv), key=key):
            lv[w] = lv[u] + 1; q.append(w); out.append(w)
    return out, lv
comps = []
for s in sorted(range(nc + nr), key=key):
    if seen[s]: continue
    comp, _ = bfs(s, None)
    for u in comp: seen[u] = True
    cs = [u for u in comp if u < nc] or comp
    st = min(cs, key=key)
    for _ in range(0 if meth == "rp" else 2):  # 端に近い始点 (最後の段の (次数, 色) が最小の列)
        order, lv = bfs(st, None); m = max(lv.values())
        last = [u for u in order if lv[u] == m and u < nc] or [u for u in order if lv[u] == m]
        nst = min(last, key=key)
        if nst == st: break
        st = nst
    order, _ = bfs(st, None)
    if meth == "rcm": order = order[::-1]
    comps.append((-len(order), col[st], order))
comps.sort(key=lambda x: (x[0], x[1]))
full = [u for _, _, o in comps for u in o]
cord = [colorder[u] for u in full if u < nc]; rord = [rows[u - nc] for u in full if u >= nc]
assert len(cord) == nc and len(rord) == nr
rank = {on: -1}
for k, (_, r) in enumerate(rord + nrows): rank[r] = k
with open(dst + '.part', 'w') as g:
    for l in head: g.write(l)
    g.write('ROWS\n'); g.write(f' {obj[0]}  {obj[1]}\n')
    for ty, r in rord + nrows: g.write(f' {ty}  {r}\n')
    g.write('COLUMNS\n'); m = 0
    for c in cord:
        it, ent = cols[c]; ent = sorted(ent, key=lambda e: rank.get(e[0], 1 << 60))
        if it: g.write(f"    M{m}  'MARKER'  'INTORG'\n")
        for r, v in ent: g.write(f'    {c}  {r}  {v}\n')
        if it: g.write(f"    M{m}  'MARKER'  'INTEND'\n"); m += 1
    for l in tail: g.write(l)
os.rename(dst + '.part', dst)
from collections import Counter
tie = sum(n for n in Counter(cc).values() if n > 1)
print(f"REORDER {os.path.basename(src)} {meth} rows {nr} cols {nc} wl_rounds {rounds} col_classes {len(set(cc))} cols_in_ties {tie} comps {len(comps)} {time.time() - t0:.1f}s", file=sys.stderr)
