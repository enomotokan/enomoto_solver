"""P58 の def と gh: 解けた数、ずらし幾何平均 (秒+1)、問題ごとの比 (種 1〜3 のずらし幾何平均)。python p58_summary.py"""
import json, math
from collections import defaultdict
rows = [json.loads(l) for l in open("res_p58.jsonl") if l.strip()]
T = defaultdict(dict)
for r in rows:
    s = r["result"].get("status") in ("optimal", "infeasible")
    T[(r["problem"], r["threads"], r["seed"])][r["tag"]] = (r["result"].get("time") if s else r["tl"], s)
for th in (1, 4):
    ks = [k for k in T if k[1] == th and len(T[k]) == 2]
    sol = {t: sum(T[k][t][1] for k in ks) for t in ("def", "gh")}
    sg = {t: math.exp(sum(math.log(T[k][t][0] + 1) for k in ks) / len(ks)) - 1 for t in ("def", "gh")}
    print(f"t{th}: 組 {len(ks)} 解けた def {sol['def']} gh {sol['gh']}  ずらし幾何平均 def {sg['def']:.2f} gh {sg['gh']:.2f} 比 {(sg['gh']+1)/(sg['def']+1):.3f}")
    per = defaultdict(list)
    for k in ks:
        per[k[0]].append(math.log((T[k]["gh"][0] + 1) / (T[k]["def"][0] + 1)))
    for p, v in sorted(per.items(), key=lambda x: -sum(x[1])):
        m = math.exp(sum(v) / len(v))
        if m > 1.15 or m < 0.87:
            print(f"   {p:22s} 比 {m:.3f}  " + " ".join(f"{T[(p, th, s)]['def'][0]:.1f}/{T[(p, th, s)]['gh'][0]:.1f}" for s in (1, 2, 3)))
