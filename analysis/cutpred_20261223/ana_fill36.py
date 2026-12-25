"""種 3〜6 を合わせた比 (秒 + 10、300 秒)。種 3・4 は tickscan_20261224 の結果 (版は違う)。問題ごとの平均を抽き直し"""
import json, math, random
D = {}
for f in ("../tickscan_20261224/res_fill300_t1.jsonl", "../tickscan_20261224/res_fill300_t1_FMjE.jsonl", "res_fill_s56.jsonl"):
    for r in map(json.loads, open(f)):
        a = r["tag"].rsplit("_", 1)[0] if r["tag"][-3:-1] == "_t" or "_" in r["tag"] else r["tag"]
        D[r["problem"], r["seed"], a] = r["result"]
print({k[2] for k in D}, sorted({k[1] for k in D}))
ok = lambda r: r["status"] in ("optimal", "infeasible"); t = lambda r: min(r["time"], 300) if ok(r) else 300
for nm, ex in (("全部", ()), ("mc11・timtab1・noswot を除く", ("mc11", "timtab1", "noswot")), ("10teams を除く", ("10teams",))):
    for S in ((3, 4), (5, 6), (3, 4, 5, 6)):
        Q = [k[:2] for k in D if k[2] == "def" and k[:2] + ("csdhp",) in D and k[1] in S and k[0] not in ex]; G = {}
        for q in Q: G.setdefault(q[0], []).append(math.log((t(D[q + ("csdhp",)]) + 10) / (t(D[q + ("def",)]) + 10)))
        v = [sum(x) / len(x) for x in G.values()]; g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
        print(nm, "種", S, len(Q), "組", f"{math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}]", "解けた", sum(ok(D[q + ('def',)]) for q in Q), "->", sum(ok(D[q + ('csdhp',)]) for q in Q))
