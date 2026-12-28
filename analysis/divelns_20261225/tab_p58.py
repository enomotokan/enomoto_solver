"""P58 の害の表: python3 tab_p58.py res_p58_1t.jsonl (比は (秒+10) の L / 既定)"""
import json, math, sys
R = {}
for d in map(json.loads, open(sys.argv[1])): R.setdefault((d["problem"], d["seed"]), {})[d["tag"]] = d["result"]
v = []; same = []; solved = [0, 0]
for (p, s), x in R.items():
    if len(x) < 2: continue
    a, b = x["def"], x["diveL"]; r = (b["time"] + 10) / (a["time"] + 10); eq = (a["nodes"], a["objective"], a["bound"]) == (b["nodes"], b["objective"], b["bound"]); same.append(eq); v.append(1 if eq else r)
    for k, y in enumerate((a, b)): solved[k] += y["status"] == "optimal"
    print(f'{p} s{s} {a["status"]}/{b["status"]} {a["time"]:.1f} -> {b["time"]:.1f} 比 {r:.3f} 節点 {a["nodes"]} -> {b["nodes"]} 解 {a["objective"]} / {b["objective"]} 下界 {a["bound"]:.6g} / {b["bound"]:.6g}' + (" 同じ道筋" if eq else ""))
g = lambda w: math.exp(sum(map(math.log, w)) / len(w))
print("組", len(v), "同じ道筋", sum(same), "解けた数", solved, f"比 (同じ道筋は 1 とする) {g(v):.3f}、58 問に薄めて {math.exp(sum(map(math.log, v)) / 58):.3f}")
