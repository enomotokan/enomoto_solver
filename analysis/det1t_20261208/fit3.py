"""LCG の手間の重みを、LCG の 1 回ごとの行で当てはめる (12 種類版): python analysis/det1t_20261208/fit3.py lcgtk_<名前>.jsonl [...] → 標準出力
(複数のファイルを合わせて当てはめる。同じ問題でも別の回として扱う)
fit2.py の続き。違い:
- 数は ticks.rs の LX の 12 種類 (7 tight = 行を締めるときに読む項、8〜11 = LCG の間の LP・LPIT・LU・LUM の生の数)。setup は診断に出る。
- LP の部分 (8〜11) は、LCG の間の重み全体を当てはめ (非負)、既存の重みとの差 (負もありうる) を出す (LCG の葉の LP を、木で当てはめた
  重みで数えると多すぎる問題 (net12) があるため)。PROP (6) は今までどおり既存の重みより減らさない。
- 既知とするのは SEP・PRE・HEUR・NODE の部分 (既存の重み)。"""
import json, sys
import numpy as np
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
NAMES = ["anal", "expl", "add", "rewatch", "scan", "setup", "prop", "tight", "lp", "lpit", "lu", "lum"]
PART = {6: 1, 8: 0, 9: 6, 10: 7, 11: 8}  # LX の番号 → 部分の番号
KNOWN = [2, 3, 4, 5]
rows = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        for wall, raw, lx in r["calls"]:
            rows.append((r["problem"], wall, raw, lx))
def nnls(A, b, iters=5000):
    x = np.zeros(A.shape[1]); AtA = A.T @ A; Atb = A.T @ b
    for _ in range(iters):
        x_old = x.copy()
        for j in range(len(x)):
            if AtA[j, j] > 0:
                x[j] = max(0.0, x[j] + (Atb[j] - AtA[j] @ x) / AtA[j, j])
        if np.max(np.abs(x - x_old)) <= 1e-10 * max(1.0, np.max(np.abs(x))):
            break
    return x
keep = [r for r in rows if r[1] >= 0.002]
mean = {}
for p in {r[0] for r in keep}:
    mean[p] = np.mean([r[1] for r in keep if r[0] == p])
y = np.array([r[1] for r in keep]); X = np.array([r[3] for r in keep], float) * 1e-9
raw = np.array([r[2] for r in keep], float)
kn = raw[:, KNOWN] @ np.array([W[k] for k in KNOWN]) * 1e-9
s = np.array([1.0 / mean[r[0]] for r in keep])
v = nnls(X * s[:, None], (y - kn) * s)
fixed = v[6] < W[1]
if fixed:
    cols = [j for j in range(12) if j != 6]
    vv = nnls(X[:, cols] * s[:, None], (y - kn - W[1] * X[:, 6]) * s)
    v = np.zeros(12); v[cols] = vv; v[6] = W[1]
extra = v.copy()
for j, k in PART.items():
    extra[j] = v[j] - W[k]
print(f"LCG の 1 回 {len(keep)} (2 ミリ秒未満を除く、全部で {len(rows)})、問題 {len(mean)}" + ("。prop は既存の重みに固定" if fixed else ""))
print("当てはめた重み (prop・lp・lpit・lu・lum は既存の重みとの差。LCG の間の重み全体は括弧の中)")
for j, n in enumerate(NAMES):
    print(f"  {n:8s} {extra[j]:.4g}" + (f" ({v[j]:.4g}、既存 {W[PART[j]]})" if j in PART else ""))
def ratio(ex):
    yA, tA = {}, {}
    for p, wall, rw, lx in rows:
        yA[p] = yA.get(p, 0) + wall
        tA[p] = tA.get(p, 0) + (sum(W[k] * rw[k] for k in range(9)) + sum(e * x for e, x in zip(ex, lx))) * 1e-9
    big = [p for p in yA if yA[p] >= 0.05]
    return {p: tA[p] / yA[p] for p in big}, yA
cur = [2.247, 0.0, 584.3, 475.2, 3.32, 175.1, 8.644, 0, 0, 0, 0, 0]
r0, yA = ratio(cur); r1, _ = ratio(list(extra))
for name, r in (("今の重み", r0), ("当てはめた重み", r1)):
    q = np.array(list(r.values()))
    print(f"{name}: 手間の秒 / 壁時計の秒 ({len(q)} 問) 中央値 {np.median(q):.3f}、幾何平均 {np.exp(np.mean(np.log(q))):.3f}、範囲 [{q.min():.3f}, {q.max():.3f}]")
for p in sorted(r0, key=lambda p: -yA[p]):
    print(f"  {p:28s} {yA[p]:8.2f}s 今 {r0[p]:7.3f} 後 {r1[p]:7.3f}")
print("ENV:", " ".join(f"ENOMOTO_T_TICKS_W_LX_{n.upper()}={e:.4g}" for n, e in zip(NAMES, extra)))
