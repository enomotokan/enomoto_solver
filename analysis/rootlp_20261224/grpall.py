"""組 (tpg) と既定 (def) の 24 問・種 1〜3 の合わせた比 (働いた回で選ばず全部)。python3 grpall.py 結果...。比は (秒 + 1) の幾何平均、区間は問題の取り直し 95%。
58 問に直した比 = 残り 34 問 (種 1 で働かず、前の p の記録にもない) を 1 とした値。"""
import json, math, random, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[r["threads"], r["problem"], r["seed"], r["tag"][:3]] = r["result"]
random.seed(1); P = sorted({k[1] for k in R}); S = sorted({k[2] for k in R}); print("問題", len(P), "種", S)
for t in (1, 4):
    for sd, nm, ps in [((s,), f"種 {s}", P) for s in S] + [(S, "全部", P), (S, "neos17 を除く", [p for p in P if p != "neos17"]), (S, "swath1 を除く", [p for p in P if p != "swath1"])]:
        d = {p: sum(math.log((R[t, p, s, "tpg"]["time"] + 1) / (R[t, p, s, "def"]["time"] + 1)) for s in sd) / len(sd) for p in ps}
        g = lambda q: math.exp(sum(d[p] for p in q) / len(q)); b = sorted(g(random.choices(ps, k=len(ps))) for _ in range(20000))
        ok = [sum(R[t, p, s, a]["status"] == "optimal" for p in ps for s in sd) for a in ("def", "tpg")]
        print(f"{t}T {nm}: {g(ps):.3f} [{b[500]:.3f}, {b[-501]:.3f}] 58 問に直して {math.exp(sum(d.values()) / 58):.4f} 解けた回 {ok[0]} → {ok[1]} / {len(ps) * len(sd)}")
for t, p in ((4, "swath1"), (1, "neos17"), (4, "neos17"), (1, "swath1"), (1, "rout")):
    print(f"{t}T {p}", [(s, round(R[t, p, s, 'def']['time'], 1), round(R[t, p, s, 'tpg']['time'], 1), R[t, p, s, 'def']['nodes'], R[t, p, s, 'tpg']['nodes']) for s in S])
