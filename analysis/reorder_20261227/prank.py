"""行と列の 2 部グラフの上の、出発点つきのページランク (利用者の案、2026-12-27)。台本だけで、ソルバーのコードは変えない。

使い方: python3 -I prank.py 元.mps [戻る確率 (既定 0.15)]  → 標準出力に「列の名前 点」を点の大きい順に書く

- 列の出発の重み: |目的の係数| × 動ける幅 を足して 1 にしたもの。目的に出る列がなければ一様。
- 辺の重み (行 i と列 j): |a_ij| × 幅_j ÷ 行 i の活動の幅 (Σ_j |a_ij| × 幅_j)。行ごとに足すと 1 になる。
  - 歩みは、列 → 行を辺の重みに比例して選び、行 → 列も辺の重みに比例して選ぶ。
  - 戻る確率で、列の出発の重みへ飛ぶ。
- 幅: 上限 − 下限。無限なら、その問題の有限の幅の最大 (なければ 1) で置き換える。0 の列 (固定) は 0。
- 名前は出力にだけ使い、点の計算には使わない。点が同じ列の順は入力の順になる (同点の数は標準エラーに出す)。
"""
import math, sys, time
import numpy as np

src = sys.argv[1]; restart = float(sys.argv[2]) if len(sys.argv) > 2 else 0.15
t0 = time.time()
sec = None; obj = None; integ = False
rows = {}; colname = []; cidx = {}; R = []; Cc = []; V = []; cost = {}; is_int = []
lo = {}; up = {}
with open(src) as f:
    for line in f:
        if line[:1] not in (' ', '\t') and line.strip():
            sec = line.split()[0]; continue
        t = line.split()
        if not t: continue
        if sec == 'ROWS':
            if t[0] == 'N':
                if obj is None: obj = t[1]
            else: rows[t[1]] = len(rows)
        elif sec == 'COLUMNS':
            if "'MARKER'" in line:
                integ = "'INTORG'" in line; continue
            c = t[0]
            if c not in cidx: cidx[c] = len(colname); colname.append(c); is_int.append(integ)
            j = cidx[c]
            for i in range(1, len(t) - 1, 2):
                if t[i] == obj: cost[j] = float(t[i + 1])
                elif t[i] in rows: R.append(rows[t[i]]); Cc.append(j); V.append(float(t[i + 1]))
        elif sec == 'BOUNDS':
            ty, c = t[0], t[2]; v = float(t[3]) if len(t) > 3 else 0.0
            j = cidx.get(c)
            if j is None: continue
            if ty in ('UP', 'UI'): up[j] = v
            elif ty in ('LO', 'LI'): lo[j] = v
            elif ty == 'FX': lo[j] = up[j] = v
            elif ty == 'FR': lo[j], up[j] = -math.inf, math.inf
            elif ty == 'MI': lo[j] = -math.inf
            elif ty == 'PL': up[j] = math.inf
            elif ty == 'BV': lo[j], up[j] = 0.0, 1.0
n, m = len(colname), len(rows)
L = np.array([lo.get(j, 0.0) for j in range(n)])
# 上限のない列は無限とみなす (整数の列も。幅は有限の最大で置き換える)
U = np.array([up.get(j, math.inf) for j in range(n)])
W = U - L
fin = np.isfinite(W)
wmax = W[fin].max() if fin.any() and W[fin].max() > 0 else 1.0
W = np.where(fin, W, wmax); W = np.maximum(W, 0.0)
R = np.array(R, dtype=np.int64); Cc = np.array(Cc, dtype=np.int64); A = np.abs(np.array(V))
E = A * W[Cc]  # 辺の重みの元
rowsum = np.bincount(R, weights=E, minlength=m)
w = np.where(rowsum[R] > 0, E / np.where(rowsum[R] > 0, rowsum[R], 1.0), 0.0)  # 行ごとに足して 1
colsum = np.bincount(Cc, weights=w, minlength=n)  # 列から出る重みの和
c = np.array([abs(cost.get(j, 0.0)) for j in range(n)]) * W
pers = c / c.sum() if c.sum() > 0 else np.full(n, 1.0 / n)
# 列の上の歩み (列 → 行 → 列 の 2 歩を 1 歩とする)。行き止まり (辺のない列) は出発の重みへ飛ぶ
p = pers.copy()
for it in range(200):
    out = np.where(colsum > 0, p / np.where(colsum > 0, colsum, 1.0), 0.0)
    rv = np.bincount(R, weights=w * out[Cc], minlength=m)  # 行に来た量
    # 行 → 列: 行ごとに足して 1 の重み w で配る
    q = np.bincount(Cc, weights=w * rv[R], minlength=n)
    dead = p[colsum <= 0].sum()
    q = (1 - restart) * q + (restart + (1 - restart) * dead / max(p.sum(), 1e-300)) * pers * p.sum()
    q /= q.sum()
    if np.abs(q - p).sum() < 1e-12:
        p = q; break
    p = q
order = sorted(range(n), key=lambda j: -p[j])
ties = n - len(set(np.round(p, 15)))
print(f"PRANK {src.split('/')[-1]} restart {restart} cols {n} rows {m} nnz {len(V)} iters {it + 1} cols_in_ties {ties} {time.time() - t0:.2f}s", file=sys.stderr)
for j in order:
    print(colname[j], f"{p[j]:.10e}", int(is_int[j]))
