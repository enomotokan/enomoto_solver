"""LINLEARN の衝突解析 (LCG 用の数 12、lin) の重みだけを当てはめる: python analysis/det1t_20261208/fitlin.py lcgtk_<名前>.jsonl
ほかの 12 種類の重みは evalw.py の LXW (= ticks.rs の既定) に固め、LCG の 1 回の壁時計の秒との差を lin の数 1 つに当てはめる
(1 回ごとの行、2 ミリ秒未満を除く、各行をその問題の 1 回あたりの平均の壁時計の秒で割る。重みは非負)。当てはめた後の問題ごとの
「手間の秒 / 壁時計の秒」も出す。"""
import json, sys
import numpy as np
W = [3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]
LXW = [0.0, 0.0, 1018.0, 121.0, 1.826, 7.545, 10.1, 2.087, -3.48, 2927.0, -1.994, -1.44]
rows = []
for l in open(sys.argv[1]):
    r = json.loads(l)
    for wall, raw, lx in r["calls"]:
        t = (sum(a * b for a, b in zip(W, raw)) + sum(a * b for a, b in zip(LXW, lx[:12]))) * 1e-9
        rows.append((r["problem"], wall, t, lx[12] * 1e-9 if len(lx) > 12 else 0.0))
keep = [r for r in rows if r[1] >= 0.002]
mean = {p: np.mean([r[1] for r in keep if r[0] == p]) for p in {r[0] for r in keep}}
s = np.array([1 / mean[r[0]] for r in keep]); y = np.array([r[1] for r in keep]); t = np.array([r[2] for r in keep]); x = np.array([r[3] for r in keep])
a = x * s; b = (y - t) * s
v = max(0.0, float(a @ b / (a @ a))) if a @ a > 0 else 0.0
print(f"LCG の 1 回 {len(keep)} (2 ミリ秒未満を除く、全部で {len(rows)})、問題 {len(mean)}。当てはめた lin の重み {v:.4g}")
yA, t0, t1 = {}, {}, {}
for p, w, tt, xx in rows:
    yA[p] = yA.get(p, 0) + w; t0[p] = t0.get(p, 0) + tt; t1[p] = t1.get(p, 0) + tt + v * xx
big = [p for p in yA if yA[p] >= 0.05]
for name, tA in (("lin の重み 0", t0), ("当てはめた lin の重み", t1)):
    q = np.array([tA[p] / yA[p] for p in big])
    print(f"{name}: 手間の秒 / 壁時計の秒 ({len(q)} 問) 中央値 {np.median(q):.3f}、幾何平均 {np.exp(np.mean(np.log(q))):.3f}、範囲 [{q.min():.3f}, {q.max():.3f}]")
for p in sorted(big, key=lambda p: -yA[p]):
    print(f"  {p:28s} {yA[p]:8.2f}s 前 {t0[p]/yA[p]:7.3f} 後 {t1[p]/yA[p]:7.3f}")
