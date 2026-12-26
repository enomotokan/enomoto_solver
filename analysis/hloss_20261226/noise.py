"""既定と RR2FIX=Shb は同じ道筋 (ノード数が同じ) だったので、秒の比はそのまま台の揺れ: python3 noise.py"""
import json
R = {}
for f in ("res.jsonl", "res3.jsonl", "res4.jsonl"):
    for r in map(json.loads, open(f)):
        if r["solver"] == "ours" and r["tag"] in ("a", "b", "shb"): R[r["problem"], r["seed"], r["tag"] == "shb"] = r["result"]
for (p, s, k), q in sorted(R.items()):
    d = R.get((p, s, False))
    if k and d and q["status"] == d["status"] == "optimal": print(p, s, "ノード", d["nodes"], q["nodes"], "秒", round(d["time"], 1), round(q["time"], 1), "比", round(q["time"] / d["time"], 2))
