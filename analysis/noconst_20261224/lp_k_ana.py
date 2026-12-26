"""lp_k.py の結果を読む: python3 lp_k_ana.py"""
import json, math, random
L = lambda f: [json.loads(l) for l in open(f)]
def ci(v):
    random.seed(1); b = sorted(sum(random.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return "%.3f [%.3f, %.3f] (%d 問)" % (math.exp(sum(v) / len(v)), math.exp(b[100]), math.exp(b[3899]), len(v))
t, o = {}, {}
for r in L("res_lp_k_netlib.jsonl"):
    print(r["a"], r["i"], len(r["rows"]), "rc", r["rc"], "計 %.3f" % sum(x[1] for x in r["rows"]))
    for p, s, st, ob in r["rows"]: t[p, r["a"]] = min(s, t.get((p, r["a"]), 9e9)); o.setdefault(p, set()).add((st, None if ob is None else "%.6g" % ob))
P = sorted({p for p, _ in t}); print("Netlib 比", ci([math.log(t[p, "kb"] / t[p, "def"]) for p in P]), "状態・目的値の違い", [(p, o[p]) for p in P if len(o[p]) > 1])
print("計 (最小) 既定 %.3f 束 %.3f" % tuple(sum(t[p, a] for p in P) for a in ("def", "kb")))
b = {}
for r in L("res_lp_k_big.jsonl"): b.setdefault(r["p"], {}).setdefault(r["a"], []).append(r)
v = []
for p, x in b.items():
    q = {a: min(r["t"] for r in x[a] if "t" in r) for a in x}; v.append(math.log(q["kb"] / q["def"]))
    print("%-28s %8.2f %8.2f %6.3f" % (p, q["def"], q["kb"], q["kb"] / q["def"]), {(r["status"], "%.8g" % r["obj"] if r.get("obj") is not None else None) for a in x for r in x[a]}, "反復同じ" if len({tuple(r.get("iters", [])) for a in x for r in x[a]}) == 1 else "反復違い " + str({a: [sum(r.get("iters", [])) for r in x[a]] for a in x}))
print("大きい LP 比", ci(v))
