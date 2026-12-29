"""HEURSHARE の選んでいない 24 問 (線 C) と P58 q1・q2 (線 D) の集計: un.out"""
import json, math, random
S = json.load(open("/home/user/enomoto_solver/analysis/rel240g_20261228/solu.json")); R = {}
for l in open("/home/user/p20/un.out"):
    w = l.split(); g, r = w[0][3:].split("_", 1); p, a = r.rsplit("_", 1)
    R[g, p, a] = (w[1] == "optimal", float(w[2]) if len(w) > 2 and w[2] != "None" else None, float(w[5]) if w[1] == "optimal" else 300.0)
def boot(m):
    rnd = random.Random(0); B = sorted(math.exp(sum(rnd.choices(m, k=len(m))) / len(m)) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (math.exp(sum(m) / len(m)), B[100], B[3900])
gap = lambda p, z: 1.0 if z is None else min(1.0, abs(z - S[p]["value"]) / max(abs(S[p]["value"]), 1e-9))
def pairs(g): return [p for (h, p, a) in R if h == g and a == "def" and (g, p, "hs") in R]
P = pairs("u"); m = []
for p in P:
    d, h = R["u", p, "def"], R["u", p, "hs"]; q = (gap(p, h[1]) + .01) / (gap(p, d[1]) + .01); m.append(math.log(q))
    print("%-24s %14s -> %14s  gap %.4f -> %.4f 比 %.3f %s" % (p, d[1], h[1], gap(p, d[1]), gap(p, h[1]), q, (d[0], d[2], h[0], h[2]) if d[0] or h[0] else ""))
if m: print("線 C:", len(P), "問", boot(m), "解けた数", sum(R["u", p, "def"][0] for p in P), sum(R["u", p, "hs"][0] for p in P), "1.3 倍以上悪い", sum(x >= math.log(1.3) for x in m), "良い", sum(x <= -math.log(1.3) for x in m), "良い/悪い (解)", sum(x < -1e-9 for x in m), sum(x > 1e-9 for x in m))
L = {q: {p: math.log((R[q, p, "hs"][2] + 10) / (R[q, p, "def"][2] + 10)) for p in pairs(q)} for q in ("q1", "q2")}
for q, v in L.items():
    if v: print(q, len(v), boot(list(v.values())), "解けた数", sum(R[q, p, "def"][0] for p in v), sum(R[q, p, "hs"][0] for p in v), {p: "%.2f" % math.exp(x) for p, x in v.items() if abs(x) > math.log(1.3)})
b = [p for p in L["q1"] if p in L["q2"]]
if b: print("線 D:", boot([(L["q1"][p] + L["q2"][p]) / 2 for p in b]), "2 並びとも 1.3 倍以上遅い", [p for p in b if min(L[q][p] for q in L) >= math.log(1.3)], "速い", [p for p in b if max(L[q][p] for q in L) <= -math.log(1.3)])
if m:
    N = {l.split()[0] for l in open("/home/user/enomoto_solver/analysis/primal20_20261229/unsel24_role.txt") if l.split()[2] == l.split()[4] == l.split()[6] == "0"}  # どちらの腕でも役も判定も動かなかった問題
    print("参考: 札が働かなかった", sorted(N), "比 1 として", boot([0.0 if p in N else x for p, x in zip(P, m)]), "除いて", boot([x for p, x in zip(P, m) if p not in N]))
    print("参考: 中央値 %.3f" % math.exp(sorted(m)[len(m) // 2] / 2 + sorted(m)[(len(m) - 1) // 2] / 2))
