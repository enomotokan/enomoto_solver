"""見張りの問題を選ぶ: LP4T の表 (res.jsonl) で、当方が解け、内点法の後の仕上げ (basis_end) まで進み、どちらかの並びで 10 秒以上の問題から、
当たる問題 (HIT) を除き、基底作りの秒 (2 つの並びの長い方) の大きい順に 20 問。"""
import json
from pathlib import Path
HIT = "cont1 cont11 qap15 neos3 graph40-40 scpm1".split(); D = {}
for r in map(json.loads, open(Path(__file__).parents[1] / "lp4t_20270101/res.jsonl")):
    e = dict(r.get("ev") or []) if r["arm"] == "our" else {}
    if "basis_end" in e: D.setdefault(r["p"], []).append((r["st"], r["t"], e["basis_end"] - e["dual_push_end"]))
W = sorted((-max(x[2] for x in v), p, max(x[1] for x in v)) for p, v in D.items() if p not in HIT and all(x[0] == "optimal" for x in v) and max(x[1] for x in v) >= 10)[:20]
for b, p, t in W: print(p, 300, f"{-b:.2f}", t)
