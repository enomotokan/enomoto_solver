"""LINLEARN が既定に入った後の重みの当てはめ直し: python analysis/det1t_20261208/fitlin.py lcgtk_<名前>.jsonl
tight (7、行を締めるときに読む項) と lin (12、LINLEARN の衝突解析) の 2 つの重みを当てはめ、ほかの 11 種類の重みは evalw.py の LXW
(= ticks.rs の 4 版目の既定) に固める。LCG の 1 回の壁時計の秒との差を、この 2 つの数に当てはめる
(1 回ごとの行、2 ミリ秒未満を除く、各行をその問題の 1 回あたりの平均の壁時計の秒で割る。重みは非負)。当てはめた後の問題ごとの
「手間の秒 / 壁時計の秒」も出す。"""
import json, sys
import numpy as np
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
LXW = [0.0, 0.0, 1018.0, 121.0, 1.826, 7.545, 10.1, 2.087, -3.48, 2927.0, -1.994, -1.44]  # 4 版目の既定 (固める 11 種類と、tight の比べの元)
rows = []
for l in open(sys.argv[1]):
    r = json.loads(l)
    for wall, raw, lx in r["calls"]:
        lx = list(lx) + [0] * (13 - len(lx))
        t = (sum(a * b for a, b in zip(W, raw)) + sum(a * b for k, (a, b) in enumerate(zip(LXW, lx[:12])) if k != 7)) * 1e-9
        rows.append((r["problem"], wall, t, np.array([lx[7], lx[12]]) * 1e-9))
keep = [r for r in rows if r[1] >= 0.002]
mean = {p: np.mean([r[1] for r in keep if r[0] == p]) for p in {r[0] for r in keep}}
s = np.array([1 / mean[r[0]] for r in keep]); y = np.array([r[1] for r in keep]); t = np.array([r[2] for r in keep]); X = np.array([r[3] for r in keep])
A = X * s[:, None]; b = (y - t) * s
def nnls(A, b, iters=5000):
    x = np.zeros(A.shape[1]); AtA = A.T @ A; Atb = A.T @ b
    for _ in range(iters):
        for j in range(len(x)):
            if AtA[j, j] > 0:
                x[j] = max(0.0, x[j] + (Atb[j] - AtA[j] @ x) / AtA[j, j])
    return x
v = nnls(A, b)
print(f"LCG の 1 回 {len(keep)} (2 ミリ秒未満を除く、全部で {len(rows)})、問題 {len(mean)}。当てはめた重み tight {v[0]:.4g} (4 版目 {LXW[7]})、lin {v[1]:.4g}")
v0 = np.array([LXW[7], 0.0])
yA, t0, t1 = {}, {}, {}
for p, w, tt, xx in rows:
    yA[p] = yA.get(p, 0) + w; t0[p] = t0.get(p, 0) + tt + v0 @ xx; t1[p] = t1.get(p, 0) + tt + v @ xx
big = [p for p in yA if yA[p] >= 0.05]
for name, tA in (("4 版目の重み", t0), ("当てはめた重み", t1)):
    q = np.array([tA[p] / yA[p] for p in big])
    print(f"{name}: 手間の秒 / 壁時計の秒 ({len(q)} 問) 中央値 {np.median(q):.3f}、幾何平均 {np.exp(np.mean(np.log(q))):.3f}、範囲 [{q.min():.3f}, {q.max():.3f}]")
for p in sorted(big, key=lambda p: -yA[p]):
    print(f"  {p:28s} {yA[p]:8.2f}s 前 {t0[p]/yA[p]:7.3f} 後 {t1[p]/yA[p]:7.3f}")
