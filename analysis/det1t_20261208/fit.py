"""LCG の手間の重みを当てはめる: python analysis/det1t_20261208/fit.py lcgtk_<名前>.jsonl [...] → 標準出力
- 行は問題ごと (その問題の LCG の 1 回の和)。目的は LCG の壁時計の秒 y。
- 既知の手間: PROP 以外の部分の生の数の増え × 既存の重み (ticks.rs の weights) × 1e-9 秒。y からこれを引いたものを当てはめる。
- 特徴: LCG の数 (ticks.rs の LX: anal・expl・add・rewatch・scan・setup・prop (= LCG の間の PROP の生の数))。
- 重みは非負の最小二乗 (座標降下)。各行を y で割り、相対の誤差をそろえる (時間の長い問題だけに合わせないため)。
- prop の重みが既存の PROP の重み (5.55) を下回るときは、PROP を既存の重みに固定し、残りの数だけを当てはめる
  (既に数えている PROP を減らすことはしない)。出すのは LX の重み (prop は既存の PROP の重みとの差)。
- 当てはめた重みで、問題ごとの「手間の秒 / 壁時計の秒」を出す (当てはめる前と後)。"""
import json, sys
import numpy as np
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]  # ticks.rs の weights の既定 (1e-9 秒)
PROP = 1
NAMES = ["anal", "expl", "add", "rewatch", "scan", "setup", "prop"]
rows = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if not r["calls"]:
            continue
        y = sum(c[0] for c in r["calls"])
        raw = np.sum([c[1] for c in r["calls"]], axis=0).astype(float)
        lx = np.sum([c[2] for c in r["calls"]], axis=0).astype(float)
        known_np = sum(W[k] * raw[k] for k in range(9) if k != PROP) * 1e-9
        known_all = sum(W[k] * raw[k] for k in range(9)) * 1e-9
        rows.append((r["problem"], y, known_np, known_all, lx, len(r["calls"])))
rows = [r for r in rows if r[1] >= 0.05]  # 壁時計の秒の和が 0.05 秒未満の問題は外す (時計の粗さ)
def nnls(A, b, iters=20000):
    x = np.zeros(A.shape[1]); AtA = A.T @ A; Atb = A.T @ b
    for _ in range(iters):
        x_old = x.copy()
        for j in range(len(x)):
            if AtA[j, j] <= 0:
                continue
            x[j] = max(0.0, x[j] + (Atb[j] - AtA[j] @ x) / AtA[j, j])
        if np.max(np.abs(x - x_old)) <= 1e-12 * max(1.0, np.max(np.abs(x))):
            break
    return x
y = np.array([r[1] for r in rows]); X = np.array([r[4] for r in rows]) * 1e-9
kn = np.array([r[2] for r in rows])
A = X / y[:, None]; b = (y - kn) / y
v = nnls(A, b)
fixed = False
if v[6] < W[PROP]:
    fixed = True
    kn2 = np.array([r[3] for r in rows])
    A2 = X[:, :6] / y[:, None]; b2 = (y - kn2) / y
    v6 = nnls(A2, b2)
    v = np.concatenate([v6, [W[PROP]]])
extra = v.copy(); extra[6] = v[6] - W[PROP]
print(f"問題 {len(rows)}、LCG の 1 回の数 {sum(r[5] for r in rows)}、壁時計の秒の和 {y.sum():.1f}")
print("当てはめた重み (1 単位あたりの手間、prop は PROP の重み 5.55 に足す分)" + ("。prop は既存の重みに固定" if fixed else ""))
for n, e in zip(NAMES, extra):
    print(f"  {n:8s} {e:.4g}")
before = np.array([r[3] for r in rows]) / y
after = (np.array([r[3] for r in rows]) + X @ extra) / y
print(f"手間の秒 / 壁時計の秒: 前 中央値 {np.median(before):.3f} (幾何平均 {np.exp(np.mean(np.log(np.maximum(before,1e-9)))):.3f})、"
      f"後 中央値 {np.median(after):.3f} (幾何平均 {np.exp(np.mean(np.log(np.maximum(after,1e-9)))):.3f})")
print("問題ごと (壁時計の秒の和、1 回の数、前、後):")
for (p, yy, _, _, _, nc), a, bb in sorted(zip(rows, before, after), key=lambda t: -t[0][1]):
    print(f"  {p:28s} {yy:8.2f}s {nc:6d} 前 {a:7.3f} 後 {bb:7.3f}")
print("ENV:", " ".join(f"ENOMOTO_T_TICKS_W_LX_{n.upper()}={e:.4g}" for n, e in zip(NAMES, extra)))
