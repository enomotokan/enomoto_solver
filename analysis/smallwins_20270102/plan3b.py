"""段 3b の組: 当たる問題のうち、既定が 1T・300 秒で解ける見込みのもの (rel240g の 1T の記録で 1 度でも 300 秒以内に解けた、3a の 30 秒で解けた、または記録がない) × q31・q32。→ jobs3b.json・rest3b.json (残り)
選びに使うのは既定の腕の記録だけで、手の結果は使わない。"""
import glob, json, random
T = {}
for f in glob.glob("../rel240g_20261228/res_*.jsonl"):
    for d in map(json.loads, open(f)):
        if d.get("solver") == "ours" and d["th"] == 1 and "time" in d: T.setdefault(d["problem"], []).append(d["time"] if d["status"] in ("optimal", "infeasible") else 9e9)
D = {d["p"]: d for d in map(json.loads, open("path1.jsonl")) if d["arm"] == "def"}; hit = json.load(open("hit.json"))["hit"]
U = sorted({p for v in hit.values() for p in v}); ok = [p for p in U if D[p]["r"] or p not in T or min(T[p]) <= 300]; est = lambda p: sum(min(t, 300) for t in T[p]) / len(T[p]) if p in T else (D[p]["r"] or {"time": 300})["time"]
for name, P in (("jobs3b", ok), ("rest3b", [p for p in U if p not in ok])):
    J = [[p, q, ["def"] + [a for a in hit if p in hit[a]]] for p in P for q in ("q31", "q32")]; random.Random(20270102).shuffle(J); json.dump(J, open(name + ".json", "w"))
    print(name, "問題", len(P), "走", sum(len(j[2]) for j in J), "見込み %.1f 時間" % (sum(est(j[0]) * len(j[2]) for j in J) / 3600))
for t in (1,): print("段 4 (1T) 18 腕 × 2 並び: %.0f 時間" % (36 * sum(est(p) for p in ok) / 3600))
print({a: (len(v), sum(p in ok for p in v)) for a, v in hit.items()})
J = json.load(open("jobs3b.json")) + [["neos-5195221-niemur", q, ["def", "D"]] for q in ("q31", "q32")]; json.dump(J, open("jobs3b.json", "w"))   # 名指しで見る問題 (README 4.1)
