"""LCGTKX の重みの当てはめ: python analysis/worse_primal_20261211/fitx.py lcgtk2_<名前>.jsonl [...]
collect2.py の LCG の 1 回ごとの行 (壁時計の秒・部分ごとの生の数の増え・LCG の数の増え) で、LCG の中の手間の重みを当てはめる
(analysis/det1t_20261208/fit3.py の形: 2 ミリ秒未満の回は除き、各行をその問題の 1 回あたりの平均の壁時計の秒で割った相対の誤差で、
負にならない最小二乗)。
- 既知 (当てはめない): LP・LPIT・LU・LUM は今の LCG の間の重み (ticks.rs の weights + lx_weights の 8〜11 の差)、SEP・PRE・HEUR・NODE は今の重み。
- 当てはめる: PROP (LCG の間の 1 単位の重み全体。今は 5.55 + 数 6 の 10.1)、anal・expl・add+rewatch (重なるので 1 つ)・scan・tight・lin・walk (説明の鎖の歩数、x2 から)。
- 出すもの: 当てはめた重みと今の重み、問題ごとの「手間の秒 / 壁時計の秒」 (今の重み・当てはめた重み) の中央値・幾何平均・範囲。"""
import json, sys
import numpy as np
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
LXW = [0.0, 0.0, 1018.0, 121.0, 1.826, 7.545, 10.1, 4.988, -3.48, 2927.0, -1.994, -1.44, 9.252, 0.0]
LPW = {0: W[0] + LXW[8], 6: W[6] + LXW[9], 7: W[7] + LXW[10], 8: W[8] + LXW[11]}
KNOWN = {2: W[2], 3: W[3], 4: W[4], 5: W[5], **LPW}
rows = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        for c in r["calls"]:
            rows.append((r["problem"], c[0], np.array(c[6], float), np.array(c[7], float)))
keep = [r for r in rows if r[1] >= 0.002]
probs = sorted({r[0] for r in keep})
mean = {p: np.mean([r[1] for r in keep if r[0] == p]) for p in probs}
NAMES = ["prop", "anal", "expl", "add+rewatch", "scan", "tight", "lin", "walk"]
def feats(raw, lx):
    return np.array([raw[1], lx[0], lx[1], lx[2] + lx[3], lx[4], lx[7], lx[12], lx[13] if len(lx) > 13 else 0.0])
CUR = np.array([W[1] + LXW[6], LXW[0], LXW[1], None, LXW[4], LXW[7], LXW[12]], dtype=object)
def cur_pred(raw, lx):
    known = sum(v * raw[k] for k, v in KNOWN.items())
    return (known + (W[1] + LXW[6]) * raw[1] + sum(LXW[k] * lx[k] for k in (0, 1, 2, 3, 4, 7, 12))) * 1e-9
def nnls(A, b, iters=20000):
    x = np.zeros(A.shape[1]); AtA = A.T @ A; Atb = A.T @ b
    for _ in range(iters):
        x_old = x.copy()
        for j in range(len(x)):
            if AtA[j, j] > 0:
                x[j] = max(0.0, x[j] + (Atb[j] - AtA[j] @ x) / AtA[j, j])
        if np.max(np.abs(x - x_old)) <= 1e-10 * max(1.0, np.max(np.abs(x))):
            break
    return x
y = np.array([r[1] for r in keep])
X = np.array([feats(r[2], r[3]) for r in keep]) * 1e-9
kn = np.array([sum(v * r[2][k] for k, v in KNOWN.items()) for r in keep]) * 1e-9
s = np.array([1.0 / mean[r[0]] for r in keep])
# 問題ごとの重さをそろえる (回の多い問題に引っぱられないように): 行の重み = 1 / sqrt(その問題の回の数)
cnt = {p: sum(1 for r in keep if r[0] == p) for p in probs}
s = s / np.sqrt([cnt[r[0]] for r in keep])
v = nnls(X * s[:, None], (y - kn) * s)
print(f"行 {len(keep)} (2 ミリ秒以上)、問題 {len(probs)}")
print("当てはめた重み (手間 / 単位):")
cur = [W[1] + LXW[6], LXW[0], LXW[1], f"{LXW[2]}+{LXW[3]}", LXW[4], LXW[7], LXW[12], LXW[13]]
for n, a, b in zip(NAMES, v, cur):
    print(f"  {n:12s} {a:10.3f}   (今 {b})")
def stats(pred_fn):
    out = []
    for p in probs:
        rs = [r for r in rows if r[0] == p]
        w = sum(r[1] for r in rs)
        if w < 0.05:
            continue
        out.append((p, sum(pred_fn(r) for r in rs) / w, w))
    a = np.array([x[1] for x in out])
    return out, np.median(a), float(np.exp(np.mean(np.log(np.maximum(a, 1e-9))))), a.min(), a.max()
o0, m0, g0, lo0, hi0 = stats(lambda r: cur_pred(r[2], r[3]))
o1, m1, g1, lo1, hi1 = stats(lambda r: (sum(vv * r[2][k] for k, vv in KNOWN.items()) * 1e-9 + feats(r[2], r[3]) @ v * 1e-9))
print(f"手間の秒 / 壁時計の秒 (LCG の壁時計の和が 0.05 秒以上の {len(o0)} 問): 今の重み 中央値 {m0:.3f} 幾何平均 {g0:.3f} 範囲 {lo0:.3f}〜{hi0:.3f}")
print(f"                                               当てはめた重み 中央値 {m1:.3f} 幾何平均 {g1:.3f} 範囲 {lo1:.3f}〜{hi1:.3f}")
print("問題ごと (壁時計の和の多い順): 問題 壁時計 今 当てはめ")
for (p, a, w), (_, b, _) in sorted(zip(o0, o1), key=lambda t: -t[0][2]):
    print(f"  {p:28s} {w:8.2f} {a:7.3f} {b:7.3f}")
