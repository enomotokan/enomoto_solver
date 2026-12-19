"""LCG の手間の重みを、LCG の 1 回ごとの行で当てはめる: python analysis/det1t_20261208/fit2.py lcgtk_<名前>.jsonl [...] → 標準出力
fit.py の 1 回ごと版。違い:
- 行は LCG の 1 回 (壁時計の秒が 2 ミリ秒未満の回は時計の粗さで外す)。各行をその問題の 1 回あたりの平均の壁時計の秒で割る
  (問題ごとの重さをそろえ、相対の誤差で当てはめる)。
- 用意 (setup) の数は、診断に出ないので 1 回ごとに 列 + 非零 (MPS から数える) を入れる。
- 当てはめ方 (既存の部分の重みは減らさない、非負の最小二乗) と、出すもの (問題ごとの手間の秒 / 壁時計の秒) は fit.py と同じ。"""
import json, sys
from pathlib import Path
import numpy as np
WT = Path(__file__).resolve().parents[2]
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
PROP = 1
NAMES = ["anal", "expl", "add", "rewatch", "scan", "setup", "prop"]
def size(p):
    n, nnz, sec = set(), 0, None
    for l in open(WT / ".miplib_cache" / f"{p}.mps"):
        if not l.strip() or l.startswith("*"):
            continue
        if not l[0].isspace():
            sec = l.split()[0]; continue
        if sec == "COLUMNS":
            t = l.split()
            if "'MARKER'" in t:
                continue
            n.add(t[0]); nnz += (len(t) - 1) // 2
    return len(n) + nnz
rows = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if not r["calls"]:
            continue
        sz = size(r["problem"])
        for wall, raw, lx in r["calls"]:
            lx = list(lx); lx[5] = sz
            rows.append((r["problem"], wall, raw, lx))
probs = sorted({r[0] for r in rows})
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
mean = {p: np.mean([r[1] for r in keep if r[0] == p]) for p in {r[0] for r in keep}}
y = np.array([r[1] for r in keep]); X = np.array([r[3] for r in keep], float) * 1e-9
raw = np.array([r[2] for r in keep], float)
kn_np = (raw @ np.array([0 if k == PROP else W[k] for k in range(9)])) * 1e-9
kn_all = (raw @ np.array(W)) * 1e-9
s = np.array([1.0 / mean[r[0]] for r in keep])
v = nnls(X * s[:, None], (y - kn_np) * s)
fixed = v[6] < W[PROP]
if fixed:
    v6 = nnls(X[:, :6] * s[:, None], (y - kn_all) * s)
    v = np.concatenate([v6, [W[PROP]]])
extra = v.copy(); extra[6] -= W[PROP]
print(f"LCG の 1 回 {len(keep)} (2 ミリ秒未満を除く、全部で {len(rows)})、問題 {len(mean)}")
print("当てはめた重み (prop は PROP の 5.55 に足す分)" + ("。prop は既存の重みに固定" if fixed else ""))
for n, e in zip(NAMES, extra):
    print(f"  {n:8s} {e:.4g}")
# 問題ごと (全部の回で)
yA = {p: 0.0 for p in probs}; bA = dict(yA); aA = dict(yA)
for p, wall, rw, lx in rows:
    k0 = sum(W[k] * rw[k] for k in range(9)) * 1e-9
    yA[p] += wall; bA[p] += k0; aA[p] += k0 + sum(e * x for e, x in zip(extra, lx)) * 1e-9 - extra[5] * 0  # setup は lx[5] に入っている
big = [p for p in probs if yA[p] >= 0.05]
bef = np.array([bA[p] / yA[p] for p in big]); aft = np.array([aA[p] / yA[p] for p in big])
print(f"手間の秒 / 壁時計の秒 (壁時計の和 0.05 秒以上の {len(big)} 問): 前 中央値 {np.median(bef):.3f}、後 中央値 {np.median(aft):.3f}、"
      f"後の幾何平均 {np.exp(np.mean(np.log(aft))):.3f}、後の範囲 [{aft.min():.3f}, {aft.max():.3f}]")
for p in sorted(big, key=lambda p: -yA[p]):
    print(f"  {p:28s} {yA[p]:8.2f}s 前 {bA[p]/yA[p]:7.3f} 後 {aA[p]/yA[p]:7.3f}")
print("ENV:", " ".join(f"ENOMOTO_T_TICKS_W_LX_{n.upper()}={e:.4g}" for n, e in zip(NAMES, extra)))
