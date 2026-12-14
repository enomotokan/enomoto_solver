"""腕ごとの時間の幾何平均 (ずらし 1 秒、時間切れ・落ちたものは上限) の def 比と、問題ごとの再標本の 95% 信頼区間。使い方: python ci.py <jsonl> <threads> <腕,...> [基準の腕]"""
import json, math, random, sys, collections
f, th, arms = sys.argv[1], sys.argv[2], sys.argv[3].split(","); base = sys.argv[4] if len(sys.argv) > 4 else "def"
R = [json.loads(l) for l in open(f) if json.loads(l)["threads"] == th]
TL = max((r["result"]["time"] or 0) for r in R if r["result"]["status"] in ("optimal", "infeasible")) if R else 60
d = {}
for r in R:
    t, st = r["result"]["time"], r["result"]["status"]
    d[(r["problem"], r["seed"], r["cfg"])] = 60.0 if (t is None or st not in ("optimal", "infeasible")) else min(t, 60.0)
print(collections.Counter((r["cfg"], r["result"]["status"]) for r in R))
for arm in arms:
    keys = sorted({(p, s) for p, s, c in d if (p, s, base) in d and (p, s, arm) in d})
    if not keys: continue
    lr = {k: math.log((d[k + (arm,)] + 1) / (d[k + (base,)] + 1)) for k in keys}
    probs = sorted({p for p, s in keys}); byp = {p: [lr[k] for k in keys if k[0] == p] for p in probs}
    m = math.exp(sum(lr.values()) / len(lr)); random.seed(0); bs = []
    for _ in range(5000):
        smp = [x for p in random.choices(probs, k=len(probs)) for x in byp[p]]; bs.append(math.exp(sum(smp) / len(smp)))
    bs.sort()
    sb = sum(1 for k in keys if d[k + (base,)] < 60); sa = sum(1 for k in keys if d[k + (arm,)] < 60)
    w = sorted(keys, key=lambda k: -lr[k])[:5]; b = sorted(keys, key=lambda k: lr[k])[:5]
    print(f"{arm}/{base}: pairs {len(keys)} SGM {m:.3f} 95% [{bs[125]:.3f}, {bs[4875]:.3f}] solved {base} {sb} {arm} {sa}")
    print("   slower", [(k[0], k[1], round(d[k + (base,)], 1), round(d[k + (arm,)], 1)) for k in w])
    print("   faster", [(k[0], k[1], round(d[k + (base,)], 1), round(d[k + (arm,)], 1)) for k in b])
