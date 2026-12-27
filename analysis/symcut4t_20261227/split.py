"""再スタートが起きた走と起きなかった走を分けて集計する。python3 split.py cmp.jsonl
秒の平均は幾何平均 (時間切れは上限の秒で数える)"""
import json, math, sys
from pathlib import Path
R = [json.loads(l) for l in open(Path(__file__).resolve().parent / sys.argv[1])]
G = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else None
f = lambda S: "なし" if not S else f"{sum(r['status'] == 'optimal' for r in S)}/{len(S)}・{G([r['time'] for r in S]):.0f} 秒"
print("| 問題 | 腕 | 全部 (解けた・秒) | 再スタートあり | 再スタートなし | 生成元が落ちた走 |\n|---|---|---|---|---|---|")
for p in dict.fromkeys(r["p"] for r in R):
    for a in ("def", "sym"):
        S = [r for r in R if r["p"] == p and r["arm"] == a]
        L = [r for r in S if any(int(x) < int(y) for x, y in r["keeps"])]
        print(f"| {p} | {a} | {f(S)} | {f([r for r in S if r['rst']])} | {f([r for r in S if not r['rst']])} | {f(L)} |")
print("\n| 問題 | 種ごとの秒の比 (sym/def) | 幾何平均 |\n|---|---|---|")
for p in dict.fromkeys(r["p"] for r in R):
    t = {(r["s"], r["arm"]): r["time"] for r in R if r["p"] == p}; q = [t[s, "sym"] / t[s, "def"] for s in sorted({s for s, _ in t})]
    print(f"| {p} | {' '.join(f'{x:.2f}' for x in q)} | {G(q):.2f} |")
