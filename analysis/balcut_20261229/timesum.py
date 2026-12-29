"""time.jsonl の集計: python3 timesum.py [time.jsonl]。秒は 600 で打ち切り、比は (秒 + 10) の f / 0。"""
import json, sys, math
D = {}
for l in open(sys.argv[1] if len(sys.argv) > 1 else "time.jsonl"): r = json.loads(l); a, *o = r["key"][3].split("+"); D.setdefault((r["key"][1], r["key"][0] + "".join("+" + x for x in o)), {}).setdefault(r["key"][2], {})[a] = r
s = lambda r: f"{r['time']:.0f}" if r["status"] in ("optimal", "infeasible") else f"— (解 {r.get('objective') and round(r['objective'], 2)}, 下界 {r.get('bound') and round(r['bound'], 2)})"
print("| スレッド | 問題 | 並び: 0 → f (秒) | 比の幾何平均 |\n|---|---|---|---|")
for (t, p), q in sorted(D.items()):
    c = {k: v for k, v in q.items() if len(v) == 2}
    if not c: continue
    z = [(min(v["f"]["time"], 600) + 10) / (min(v["0"]["time"], 600) + 10) for v in c.values()]
    print(f"| {t} | {p} | " + "、".join(f"{k}: {s(v['0'])} → {s(v['f'])}" for k, v in c.items()) + f" | {math.exp(sum(map(math.log, z)) / len(z)):.2f} |")
