"""HEURSHARE の集計: hs.out → P58 の秒+10 の比 (ブートストラップ)・解けた数・種ごとの差、8 問の終わりの解"""
import collections, math, random
R = {}
for l in open("/home/user/p20/hs.out"):
    w = l.split(); g, rest = w[0][3:].split("_", 1); p, a, s = rest.rsplit("_", 2)
    R[g, p, a, s] = (w[1], float(w[2]) if w[1] != "落" and w[2] != "None" else math.inf, float(w[5]) if len(w) > 5 else 300.0)
ok = lambda r: r[0] == "optimal"; t = lambda r: r[2] if ok(r) else 300.0
P = sorted({k[1] for k in R if k[0] == "p58"}); S = ["s1", "s2"]
q = collections.defaultdict(dict)
for s in S:
    C = [p for p in P if all(("p58", p, a, s) in R for a in ("def", "hs"))]
    for p in C: q[p][s] = math.log((t(R["p58", p, "hs", s]) + 10) / (t(R["p58", p, "def", s]) + 10))
    if C: print("P58", s, "組", len(C), "解けた数 既定/HS", [sum(ok(R["p58", p, a, s]) for p in C) for a in ("def", "hs")], "比 %.3f" % math.exp(sum(q[p][s] for p in C) / len(C)))
m = [sum(v.values()) / len(v) for v in q.values()]; rnd = random.Random(0)
if m:
    B = sorted(math.exp(sum(rnd.choices(m, k=len(m))) / len(m)) for _ in range(4000)); print("P58 全体 %.3f [%.3f, %.3f]" % (math.exp(sum(m) / len(m)), B[100], B[3900]))
both = {p: v for p, v in q.items() if len(v) == 2}; L = math.log(1.3)
print("2 種とも 1.3 倍以上遅い", [p for p, v in both.items() if min(v.values()) >= L], "速い", [p for p, v in both.items() if max(v.values()) <= -L])
for p in sorted(q, key=lambda p: -abs(sum(q[p].values())))[:14]: print(" ", p, {s: "%.2f" % math.exp(v) for s, v in q[p].items()}, [(a, s, R["p58", p, a, s][0], round(R["p58", p, a, s][2], 1)) for s in q[p] for a in ("def", "hs")])
for p in sorted({k[1] for k in R if k[0] == "e8"}): print("E8", p, {s: [R.get(("e8", p, a, s), (0, None))[1] for a in ("def", "hs")] for s in S})
