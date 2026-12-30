"""10 節の表: python3 q0sum.py 出力.jsonl... (腕を既定と比べる。比は (秒 + 10) の相乗平均、解けなければ 300 秒)"""
import json, math, sys, collections
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["perm"], r["seed"], r["arm"]] = r
print("走", len(R), "誤り", sum("WRONG" in r for r in R.values())); ok = lambda r: r["status"] in ("optimal", "infeasible"); t = lambda r: r["time"] if ok(r) else 300.0
for a in ("1", "p", "s"):
    P = [(k, R[k[:3] + ("off",)], r) for k, r in R.items() if k[3] == a and k[:3] + ("off",) in R]
    if not P: continue
    g = lambda P: math.exp(sum(math.log((t(r) + 10) / (t(o) + 10)) for _, o, r in P) / len(P))
    hi = lambda r: r["bound"] if r["bound"] is not None else -math.inf; tol = lambda o, r: 1e-4 * max(abs(hi(o)), abs(hi(r)), 1e-2)
    U = [(k, o, r) for k, o, r in P if not ok(o) and not ok(r)]
    print(f"形 {a}: 組 {len(P)} 比 {g(P):.4f} 解けた {sum(ok(o) for _, o, _ in P)} → {sum(ok(r) for *_, r in P)} / 両方解けない {len(U)}: 下界の勝ち {sum(hi(r) - hi(o) > tol(o, r) for _, o, r in U)} 負け {sum(hi(o) - hi(r) > tol(o, r) for _, o, r in U)}", {x: round(g([p for p in P if p[0][1] == x]), 4) for x in sorted({k[1] for k, *_ in P})})
    D = collections.defaultdict(list)
    for p in P: D[p[0][0]].append(p)
    for n, q in sorted(D.items(), key=lambda q: g(q[1])):
        if abs(g(q) - 1) > .03 or sum(ok(o) for _, o, _ in q) != sum(ok(r) for *_, r in q): print(f"   {n} {g(q):.3f}", " ".join(f"{t(o):.0f}{'' if ok(o) else 'x'}→{t(r):.0f}{'' if ok(r) else 'x'}" for _, o, r in sorted(q, key=lambda p: p[0])))
