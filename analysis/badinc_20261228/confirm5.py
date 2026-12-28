#!/usr/bin/env python3
"""gt の 2 度目の確かめの集計 (README 5.2 の線): 組ごとの終わりの値と γ、勝ち・分け・負け"""
import json
from pathlib import Path
D = Path(__file__).parent; O = {"brazil3": 24, "nexp-150-20-8-5": 231, "academictimetablesmall": 0, "neos-3216931-puriri": 71320, "satellites2-40": -19}; R = {}
for f in D.glob("res_e*.jsonl"):
    for l in open(f):
        d = json.loads(l); a, _, q = d["tag"].split("_"); R.setdefault((d["problem"].removesuffix("_q1"), q, d["seed"]), {})[a[:-1]] = d["result"]
g = lambda z, o: 1.0 if z is None else abs(z - o) / max(abs(z), abs(o), 1e-9)
W = [0, 0, 0]; S = 0.0
for (p, q, s), r in sorted(R.items()):
    if len(r) < 2: print("欠け", p, q, s); continue
    x, y = (r[a].get("objective") for a in ("def", "gt")); u, v = g(x, O[p]), g(y, O[p]); better = -1 if y is None else (0 if x is None else x - y)
    W[0 if better > 1e-6 else 2 if better < -1e-6 else 1] += 1; S += v - u
    print(f"{p:24s} {q} s{s} {x} → {y}  γ {u:.3f} → {v:.3f}")
print("勝ち・分け・負け", W, "γ の平均の差 %.3f" % (S / max(sum(W), 1)))
