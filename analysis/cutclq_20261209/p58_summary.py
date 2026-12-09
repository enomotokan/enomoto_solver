"""P58 の 2 つの印: 解けた数、ずらし幾何平均 (秒+1)、問題ごとの比 (種ごとのずらし幾何平均)。python p58_summary.py [res.jsonl 基準の印 比べる印] (既定 res_p58.jsonl def gh)"""
import json, math, sys
from collections import defaultdict
F, A, B = (sys.argv[1:4] if len(sys.argv) > 3 else ("res_p58.jsonl", "def", "gh"))
rows = [json.loads(l) for l in open(F) if l.strip()]
T = defaultdict(dict)
for r in rows:
    s = r["result"].get("status") in ("optimal", "infeasible")
    T[(r["problem"], r["threads"], r["seed"])][r["tag"]] = (r["result"].get("time") if s else r["tl"], s)
for th in (1, 4):
    ks = [k for k in T if k[1] == th and len(T[k]) == 2]
    sol = {t: sum(T[k][t][1] for k in ks) for t in (A, B)}
    sg = {t: math.exp(sum(math.log(T[k][t][0] + 1) for k in ks) / len(ks)) - 1 for t in (A, B)}
    print(f"t{th}: 組 {len(ks)} 解けた {A} {sol[A]} {B} {sol[B]}  ずらし幾何平均 {A} {sg[A]:.2f} {B} {sg[B]:.2f} 比 {(sg[B]+1)/(sg[A]+1):.3f}")
    per = defaultdict(list)
    for k in ks:
        per[k[0]].append(math.log((T[k][B][0] + 1) / (T[k][A][0] + 1)))
    for p, v in sorted(per.items(), key=lambda x: -sum(x[1])):
        m = math.exp(sum(v) / len(v))
        if m > 1.15 or m < 0.87:
            print(f"   {p:22s} 比 {m:.3f}  " + " ".join(f"{T[(p, th, s)][A][0]:.1f}/{T[(p, th, s)][B][0]:.1f}" for s in sorted({k[2] for k in ks if k[0] == p})))
