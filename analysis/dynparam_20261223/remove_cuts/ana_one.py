"""保留の 5 個を分ける計測の表: python3 ana_one.py。腕ごとに (秒+10) の比 (既定 def4 に対する値、同じ道筋は 1 と数える)。"""
import json, math, random
from pathlib import Path
D = {}
for r in map(json.loads, open(Path(__file__).with_name("res_b.jsonl"))):
    D[(r["problem"], r["seed"], r["tag"][4:])] = r["result"]
A = ["x_nk", "x_nd", "x_gate", "x_maxlen", "x_eps", "x_mxeps", "b2c"]
key = lambda x: (x["status"], x["nodes"], x["objective"], x["root_bound"])
P = sorted({k[0] for k in D if k[2] == "x_nk"}); L = {a: {} for a in A}
for p in P:
    for s in (3, 4):
        b = D.get((p, s, "def4"))
        if not b: continue
        o = [f"{p:14} {s} 既定 {b['time']:5.0f}"]
        for a in A:
            x = D.get((p, s, a))
            if not x: o.append(f"{a} -"); continue
            same = b["status"] == x["status"] == "optimal" and key(b) == key(x)
            L[a].setdefault(p, []).append(0 if same else math.log((min(x["time"], 300) + 10) / (min(b["time"], 300) + 10)))
            o.append(f"{a} {x['time']:.0f}{'=' if same else ''}{'' if x['status'] == 'optimal' else '★'}")
        print("  ".join(o))
random.seed(1)
for a in A:
    v = list(L[a].values()); f = lambda w: math.exp(sum(map(sum, w)) / sum(map(len, w)))
    b = sorted(f(random.choices(v, k=len(v))) for _ in range(4000)); print(a, sum(map(len, v)), "%.3f [%.3f, %.3f]" % (f(v), b[100], b[3900]))
