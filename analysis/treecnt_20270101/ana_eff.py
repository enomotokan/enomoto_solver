"""小さな木: 同じ手間での下界 (閉じた %)。手間は 1 節あたり一定とみなした近似。total = 強分枝も入れた反復、node = 節の LP の反復だけ"""
import json, collections
from probs import GROUP
R = collections.defaultdict(dict)
for l in open("gub_tree.jsonl"):
    r = json.loads(l)
    if r.get("curve"): R[r["problem"], r["seed"]][r["arm"]] = r
def at(r, E, k): c = r["curve"]; m = int(len(c) * min(1, E / max(1, r[k]))); return 100 * max(0, c[m - 1]) if m else 0.0
W = {(k, a): [0, 0] for k in ("iters", "nodeit") for a in ("CR", "MIX")}
print("問題 群 | 節 C/CR/MIX | 全反復(千) | 節LP反復 | 同じ節数で | 同じ全反復で | 同じ節LP反復で (どれも C/CR/MIX 閉じた%)")
for (p, s), a in R.items():
    if len(a) < 3: continue
    v = [a[k] for k in ("C", "CR", "MIX")]; N = min(len(r["curve"]) for r in v); f = lambda L: "/".join(f"{x:.1f}" for x in L); o = [[100 * max(0, r["curve"][N - 1]) for r in v]]
    for k in ("iters", "nodeit"):
        E = min(r[k] for r in v); q = [at(r, E, k) for r in v]; o.append(q)
        for nm, x in (("CR", q[1]), ("MIX", q[2])): W[k, nm][0] += x - q[0] >= 5; W[k, nm][1] += q[0] - x >= 5
    print(p, GROUP[p], "|", "/".join(str(r["done"]) for r in v), "|", "/".join(f"{r['iters']/1e3:.0f}" for r in v), "|", "/".join(str(r["nodeit"]) for r in v), "|", " | ".join(map(f, o)))
print("5 ポイント以上 良い/悪い:", W, "問題", len(R))
