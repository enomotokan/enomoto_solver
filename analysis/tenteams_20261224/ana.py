"""10teams の時間の分布。python3 ana.py res_[012].jsonl (HiGHS は res_highs.jsonl) > ana.md。時間切れは上限の 300 秒"""
import json, math, sys
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R.setdefault(r["tag"], {})[r["seed"]] = r["result"]
H = {r["seed"]: {"status": "optimal" if "Optimal" in r["status"] else "time_limit", **{k: r[k] for k in ("time", "nodes")}, "objective": r["obj"]} for r in map(json.loads, open("res_highs.jsonl"))}
R["HiGHS 1.16.1"] = H
print("| 腕 | 回 | 解けた | 最小 | 25% | 中央 | 75% | 最大 | (秒+10) の相乗平均 - 10 | 根で終わった (1 ノード以下) | 値の誤り |\n|---|---|---|---|---|---|---|---|---|---|---|")
for a, v in R.items():
    t = sorted(min(r["time"], 300) if r["status"] == "optimal" else 300 for r in v.values()); n = len(t); q = lambda p: t[round(p * (n - 1))]
    print(f"| {a} | {n} | {sum(r['status']=='optimal' for r in v.values())} | {t[0]:.1f} | {q(.25):.1f} | {q(.5):.1f} | {q(.75):.1f} | {t[-1]:.1f} | {math.exp(sum(math.log(x+10) for x in t)/n)-10:.1f} | {sum(r['status']=='optimal' and r['nodes']<=1 for r in v.values())} | {sum(r['status']=='optimal' and abs(r['objective']-924)>1e-3 for r in v.values())} |")
print("\n既定の腕で根で終わった間隔:", [k for k, r in sorted(R["def"].items()) if r["nodes"] <= 1], "間隔 8 の秒", round(R["def"][8]["time"], 1))
