"""python3 irsum.py: 命令数の比 (cap1 ÷ base) と道筋の一致"""
import json, math
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open("res_ir.jsonl"))}; X = []
for (t, p), b in sorted(R.items()):
    c = R.get(("cap1", p))
    if t != "base" or not c or not c["ir"]: continue
    k = lambda r: (r["result"]["nodes"], r["result"]["objective"], r["dyncount"]["lp_iters"], r["dyncount"].get("ticks")); X.append(math.log(c["ir"] / b["ir"]))
    print(f"{p:18s} {b['ir']/1e9:8.2f} G 比 {c['ir']/b['ir']:.4f} 道筋 {'同じ' if k(b)==k(c) else '違う '+str((k(b),k(c)))}")
print(f"{len(X)} 問 幾何平均 {math.exp(sum(X)/len(X)):.4f}")
