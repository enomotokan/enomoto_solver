"""0.5 の下界の得のうち、新しい形が残した割合を (問題, 種) ごとに出す。python3 keepshare.py <res.jsonl,...> [腕の札、既定 tq_p]"""
import json, sys
from collections import defaultdict
from statistics import mean, median
from rate import solu
T = sys.argv[2] if len(sys.argv) > 2 else "tq_p"; DD, HH = T[:3] + "d", T[:3] + "h"
D = defaultdict(dict)
for f in sys.argv[1].split(","):
    for r in map(json.loads, open(f)): D[r["problem"], r["seed"]][r["tag"]] = r["result"]
Q = defaultdict(list)
for (p, s), x in sorted(D.items()):
    if {DD, HH, T} <= set(x) and p in solu and solu[p].get("value") is not None and all(x[t].get("bound") is not None for t in x):
        v = float(solu[p]["value"]); a, b, c = [abs(v - float(x[t]["bound"])) / max(1, abs(v)) for t in (DD, HH, T)]
        if a - b > max(1e-6, .01 * max(a, b)): Q[p].append((s, (a - c) / (a - b)))
for p, q in Q.items(): print(p, "、".join(f"種 {s} {k:.0%}" for s, k in q))
A = [k for q in Q.values() for _, k in q]; M = [mean(k for _, k in q) for q in Q.values()]
print(f"0.5 で得のある {len(A)} 対: 平均 {mean(A):.0%}・中央 {median(A):.0%}・半分以上残る {sum(k >= .5 for k in A)} 対。問題ごとの平均の平均 {mean(M):.0%}、半分以上残る {sum(m >= .5 for m in M)} / {len(M)} 問")
