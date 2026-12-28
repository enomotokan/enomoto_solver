"""ab.py の結果の表: python3 ab_tab.py <jsonl>"""
import json, sys
print("| 問題 | 並べ替え | 腕 | 終わり方 | 秒 | ノード | 解 | 下界 | 反転 (本・秒) | 途中の切り替え |\n|---|---|---|---|---|---|---|---|---|---|")
R = [json.loads(l) for l in open(sys.argv[1])]
for r in sorted(R, key=lambda r: ([x["p"] for x in R].index(r["p"]), r["q"], r["arm"])):
    f = lambda v: "-" if v is None else f"{v:.8g}"
    print(f"| {r['p']} | {r['q']} | {r['arm']} | {r['status']} | {f(r['time'] and round(r['time'], 1))} | {r['nodes']} | {f(r['obj'])} | {f(r['bound'])} | {r['flips']}・{r['flip_s']} | {r['mid']} |")
