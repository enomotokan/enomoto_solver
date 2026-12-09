"""LinClock の 1 単位あたりの重さを当てはめる: python analysis/det1t_20261208/fitlc.py lc_<名前>.jsonl [...] → 標準出力
- 区間ごと (0 線形の解析 lin、1 線形の伝播 tight、2 節の伝播 rewatch・scan、3 節の解析 anal・expl) に、問題ごとの壁時計のマイクロ秒を、
  その区間の数で非負の最小二乗で当てはめる。各行をその問題の壁時計のマイクロ秒で割り、相対の誤差でそろえる (少数の重い問題に引かれない)。
- 区間の壁時計が 1 ミリ秒未満の問題は、その区間の当てはめから外す (時計の粗さ)。
- 相対の誤差の最小二乗は、重い裾があると小さめに当てはめ、その度合いが区間で違う (区間ごとの「予測 / 壁時計」の中央値が 0.37〜0.91 と
  ばらついた)。門と溜めの判定は区間の間の比だけを使うので、区間ごとに重さを「予測 / 壁時計」の中央値で割り、どの区間も中央値 1 にそろえる。
- 当てはめた後、問題ごとに「線形 (区間 0+1) / 節 (区間 2+3)」を、壁時計と重みを掛けた数で比べる (比の比が 1 に近いほどよい)。
  重みを掛けない生の数 (H7if の版) の比も並べる。"""
import json, sys
import numpy as np
SEC = [("lin", [12]), ("tight", [7]), ("rewatch,scan", [3, 4]), ("anal,expl", [0, 1])]
rows = []
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if any(s[0] > 0 for s in r["sec"]):
            rows.append(r)
def nnls(A, b, iters=5000):
    x = np.zeros(A.shape[1]); AtA = A.T @ A; Atb = A.T @ b
    for _ in range(iters):
        for j in range(len(x)):
            if AtA[j, j] > 0:
                x[j] = max(0.0, x[j] + (Atb[j] - AtA[j] @ x) / AtA[j, j])
    return x
W = {}
print(f"問題 (回) {len(rows)}")
for s, (nm, kinds) in enumerate(SEC):
    ys, Xs = [], []
    for r in rows:
        ns, c1, c2 = r["sec"][s]
        if ns >= 1e6:
            ys.append(ns * 1e-3); Xs.append([c1, c2][:len(kinds)])
    y = np.array(ys); X = np.array(Xs, float)
    v = nnls(X / y[:, None], np.ones_like(y))
    v = v / np.median((X @ v) / y)
    for k, w in zip(kinds, v):
        W[k] = w
    pred = X @ v
    q = pred / y
    print(f"  区間 {s} ({nm}): 問題 {len(y)}、重さ (マイクロ秒 / 単位) " + ", ".join(f"{k}={w:.4g}" for k, w in zip(kinds, v)) + f"、予測 / 壁時計 の中央値 {np.median(q):.3f}、範囲 [{q.min():.3f}, {q.max():.3f}]")
def lc(r, w):
    t = [r["sec"][s][1] * w.get(SEC[s][1][0], 1.0) + (r["sec"][s][2] * w.get(SEC[s][1][1], 1.0) if len(SEC[s][1]) > 1 else 0) for s in range(4)]
    return t
out = []
for r in rows:
    wall = [r["sec"][s][0] for s in range(4)]
    if wall[0] + wall[1] < 1e6 or wall[2] + wall[3] < 1e6:
        continue
    rw = (wall[0] + wall[1]) / (wall[2] + wall[3])
    a = lc(r, W); b = lc(r, {})
    if a[2] + a[3] <= 0 or b[2] + b[3] <= 0:
        continue
    ra = (a[0] + a[1]) / (a[2] + a[3]); rb = (b[0] + b[1]) / (b[2] + b[3])
    out.append((r["problem"], r["threads"], rw, ra / rw, rb / rw))
qa = np.array([o[3] for o in out if o[3] > 0 and o[4] > 0]); qb = np.array([o[4] for o in out if o[3] > 0 and o[4] > 0])
print(f"「線形/節」の比の、壁時計に対する比 ({len(out)} 回): 重みあり 幾何平均 {np.exp(np.mean(np.log(qa))):.3f} 中央値 {np.median(qa):.3f} 範囲 [{qa.min():.3f}, {qa.max():.3f}]、"
      f"生の数 幾何平均 {np.exp(np.mean(np.log(qb))):.3f} 中央値 {np.median(qb):.3f}")
for p, th, rw, a, b in sorted(out, key=lambda o: (o[0], o[1])):
    print(f"  {p:28s} {th}T 壁時計の線形/節 {rw:8.3f}  重みあり/壁時計 {a:7.3f}  生の数/壁時計 {b:7.3f}")
print("ENV:", " ".join(f"ENOMOTO_T_LINCLOCK_W_{n.upper()}={W[k]:.4g}" for k, n in [(12, 'lin'), (7, 'tight'), (3, 'rewatch'), (4, 'scan'), (0, 'anal'), (1, 'expl')] if k in W))
