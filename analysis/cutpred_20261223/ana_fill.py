"""TICKFILL=csdhp / 既定 の P58 1T 300 秒 種 5・6 の集計。python3 ana_fill.py [--trim] (--trim は組の片方だけの行を外して書き直す)
比は (秒 + 1) の幾何平均 (時間切れは 300 秒)、区間は問題ごとの抽き直し 95%"""
import json, math, random, sys
F = "res_fill_s56.jsonl"; L = open(F).read().splitlines(); D = {}
for r in map(json.loads, L): D[r["problem"], r["seed"], r["tag"]] = r["result"]
if "--trim" in sys.argv:
    K = [l for l in L for r in [json.loads(l)] if all((r["problem"], r["seed"], t) in D for t in ("def", "csdhp"))]
    print("行", len(L), "->", len(K)); open(F, "w").write("\n".join(K) + "\n")
P = sorted({k[:2] for k in D if all(k[:2] + (t,) in D for t in ("def", "csdhp"))})
C = 10 if "--ten" in sys.argv else 1  # --ten: tickscan_20261224/ana_ab.py と同じ (秒 + 10)
S = ("optimal", "infeasible"); t = lambda r: min(r["time"], 300) if r["status"] in S else 300
def show(name, Q):
    if not Q: return
    G = {}
    for q in Q: G.setdefault(q[0], []).append(math.log((t(D[q + ("csdhp",)]) + C) / (t(D[q + ("def",)]) + C)))
    g = list(G.values()); f = lambda h: math.exp(sum(map(sum, h)) / sum(map(len, h))); rnd = random.Random(1)
    b = sorted(f(rnd.choices(g, k=len(g))) for _ in range(4000))
    print(f"{name}: {len(Q)} 組、{f(g):.3f} [{b[100]:.3f}, {b[3899]:.3f}]、解けた 既定 {sum(D[q+('def',)]['status'] in S for q in Q)} / csdhp {sum(D[q+('csdhp',)]['status'] in S for q in Q)}")
for s in (5, 6, None):
    Q = [q for q in P if s in (None, q[1])]; n = f"種 {s or '5・6'}"
    show(n, Q)
    if s is None:
        same = lambda q: D[q+("def",)]["status"] in S and D[q+("def",)].get("nodes") == D[q+("csdhp",)].get("nodes")
        show(" mc11・timtab1・noswot を除く", [q for q in Q if q[0] not in ("mc11", "timtab1", "noswot")]); show(" 10teams を除く", [q for q in Q if q[0] != "10teams"]); show(" 同じノード数", [q for q in Q if same(q)])
for q in P:
    a, b = D[q+("def",)], D[q+("csdhp",)]
    if a.get("objective") is not None and b.get("objective") is not None and a["status"] == b["status"] == "optimal" and abs(a["objective"] - b["objective"]) > 1e-4 * max(1, abs(a["objective"])): print("目的値の食い違い", q, a, b)
