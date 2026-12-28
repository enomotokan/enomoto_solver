"""python3 absum.py: 交互の組ごとの CPU 秒の比 (cap1 ÷ base1)"""
import json, math
R = {(r["p"], r["i"], r["v"]): r for r in map(json.loads, open("ab.jsonl"))}
for p in ("pk1", "mc11", "roll3000"):
    P = [(R[p, i, "base1"], R[p, i, "cap1"]) for i in range(5) if (p, i, "cap1") in R and (p, i, "base1") in R]
    X = [c["cpu"] / b["cpu"] for b, c in P]
    print(p, len(X), "組 比の幾何平均", round(math.exp(sum(map(math.log, X)) / len(X)), 4), [round(x, 3) for x in X], "道筋", "同じ" if len({(r["nodes"], r["obj"], r["st"]) for q in P for r in q}) == 1 else "違う")
