"""breadth.json の集計: python3 breadth_tab.py"""
import json, statistics as S
from collections import defaultdict
R = json.load(open("breadth.json")); G = defaultdict(list)
for r in R: G[r["problem"]].append(r)
q = lambda v: S.median(v)
rows = [(p, len(v), sum(r["n"] > 0 for r in v), q([r["n"] for r in v]), q([r["redo"] for r in v]), q([r["redo"] / r["T"] for r in v if r["T"] > 0]), max(r["redo"] / r["T"] for r in v), q([r["T"] for r in v])) for p, v in G.items()]
print(len(rows), "問", sum(x[1] for x in rows), "本。再スタートが 1 本でもある問題", sum(x[2] > 0 for x in rows), "、半分以上の走で", sum(x[2] * 2 >= x[1] for x in rows))
for t in (0.02, 0.05, 0.1, 0.2): print(f"やり直しの根が求解の {t:.0%} 超: 中央値で {sum(x[5] > t for x in rows)} 問 (うち求解 10 秒以上 {sum(x[5] > t and x[7] >= 10 for x in rows)}), 1 本でも {sum(x[6] > t for x in rows)} 問")
print("| 問題 | 本 | 再スタートした本 | 回数 | やり直し (秒) | 割合 (中央値) | 最大 | 求解 (秒) |\n|---|---|---|---|---|---|---|---|")
for x in sorted(rows, key=lambda x: -x[5])[:24]: print(f"| {x[0]} | {x[1]} | {x[2]} | {x[3]:.0f} | {x[4]:.1f} | {x[5]:.0%} | {x[6]:.0%} | {x[7]:.0f} |")
print("\n確かめ直しの結論なしが 1 回以上ある問題")
print("| 問題 | 本 | 結論なしのある本 | 確かめ/結論なし (最大の本) | その間の秒 (目安、最大) | 求解 |\n|---|---|---|---|---|---|")
z = []
for p, v in G.items():
    w = [r for r in v if r["fresh"][1] > 0]
    if w: m = max(w, key=lambda r: r["fresh"][1]); z.append((p, len(v), len(w), m["fresh"], max(r["fresh_secs"] for r in w), q([r["T"] for r in v])))
for x in sorted(z, key=lambda x: -x[4]): print(f"| {x[0]} | {x[1]} | {x[2]} | {x[3][0]} / {x[3][1]} | {x[4]:.0f} | {x[5]:.0f} |")
