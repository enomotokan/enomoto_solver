"""P58 の腕の比べ: python3 ana_ab.py 結果.jsonl ... 。(秒+10) の相乗平均の比 (def を 1)、問題で引き直す bootstrap の 95% 区間、解けた数、目的値の食い違い。"""
import json, math, random, sys
from collections import defaultdict
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); a, t = r["tag"].rsplit("_", 1); R[(t, a, r["problem"], r["seed"])] = (r["result"], r["tl"])
sec = lambda x: min(x[0].get("time") or x[1], x[1]) if x[0].get("status") in ("optimal", "infeasible") else x[1]
ok = lambda x: x[0].get("status") in ("optimal", "infeasible")
for t in sorted({k[0] for k in R}):
    for a in sorted({k[1] for k in R if k[0] == t} - {"def"}):
        ks = [(p, s) for (tt, aa, p, s) in R if tt == t and aa == a and (t, "def", p, s) in R]
        per = defaultdict(list); s0 = s1 = 0; bad = []
        for p, s in ks:
            d, x = R[(t, "def", p, s)], R[(t, a, p, s)]
            per[p].append(math.log((sec(x) + 10) / (sec(d) + 10))); s0 += ok(d); s1 += ok(x)
            if ok(d) and ok(x) and d[0].get("objective") is not None and x[0].get("objective") is not None and abs(d[0]["objective"] - x[0]["objective"]) > 1e-6 * max(1, abs(d[0]["objective"])): bad.append(p)
            if x[0].get("status") == "crash": bad.append(p + "(落ちた)")
        v = [sum(z) / len(z) for z in per.values()]; g = random.Random(1)
        b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
        print(f"{t} {a}: {len(ks)} 組 {len(v)} 問 比 {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}] 解けた {s0} -> {s1} 食い違い {bad}")
        o = sorted((sum(z) / len(z), p) for p, z in per.items())
        fmt = lambda q: f"{q[1]} {math.exp(q[0]):.2f}(" + ",".join(f"{sec(R[(t,'def',q[1],s)]):.0f}→{sec(R[(t,a,q[1],s)]):.0f}" for p, s in ks if p == q[1]) + ")"
        print("   速い:", "、".join(map(fmt, o[:6]))); print("   遅い:", "、".join(map(fmt, o[:-7:-1])))
