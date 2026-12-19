"""与えた重みで、LCG の 1 回の「手間の秒 / 壁時計の秒」を問題ごとに出す: python analysis/det1t_20261208/evalw.py lcgtk_<名前>.jsonl
重みは ticks.rs の既定 (部分の weights と LX の lx_weights) と同じ値をここに写す。当てはめはしない (確かめ用)。"""
import json, sys
import numpy as np
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
LXW = [0.0, 0.0, 1018.0, 121.0, 1.826, 7.545, 10.1, 4.988, -3.48, 2927.0, -1.994, -1.44, 9.252]  # 5 版目 (tight・lin を当てはめ直した)。4 版目は tight 2.087・lin 0  # 3 版目は [2.247, 0, 584.3, 475.2, 3.32, 175.1, 8.644] (7 種類)
y, t, n = {}, {}, {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    for wall, raw, lx in r["calls"]:
        p = r["problem"]
        y[p] = y.get(p, 0) + wall; n[p] = n.get(p, 0) + 1
        t[p] = t.get(p, 0) + (sum(a * b for a, b in zip(W, raw)) + sum(a * b for a, b in zip(LXW, lx))) * 1e-9
big = [p for p in y if y[p] >= 0.05]
q = np.array([t[p] / y[p] for p in big])
print(f"壁時計の和 0.05 秒以上の {len(big)} 問: 手間の秒 / 壁時計の秒 中央値 {np.median(q):.3f}、幾何平均 {np.exp(np.mean(np.log(q))):.3f}、範囲 [{q.min():.3f}, {q.max():.3f}]")
for p in sorted(big, key=lambda p: -y[p]):
    print(f"  {p:28s} {y[p]:8.2f}s {n[p]:6d} 回 {t[p]/y[p]:7.3f}")
