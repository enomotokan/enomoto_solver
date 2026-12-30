"""HEURSHARE_RETRY=r の線 F・G・H の集計: rt.out"""
import json, math, random, gzip
D = "/home/user/p20/"; S = json.load(open("/home/user/enomoto_solver/analysis/rel240g_20261228/solu.json")); R = {}; T = math.log(1.3)
for l in open(D + "rt.out"):
    w = l.split(); g, r = w[0][3:].split("_", 1); p, a, s = r.rsplit("_", 2); R[g, p, a, s] = (w[1] == "optimal", float(w[2]) if len(w) > 2 and w[2] != "None" else None, float(w[5]) if w[1] == "optimal" else 300.0)
gap = lambda p, z: 1.0 if z is None else min(1.0, abs(z - S[p]["value"]) / max(abs(S[p]["value"]), 1e-9))
def tries(g, p, s): return sum("HEURSHARE:" in l and " retry " in l for l in gzip.open(f"{D}logs/rt_{g}_{p}_r_{s}.log.gz", "rt", errors="replace"))
def boot(m):
    rnd = random.Random(0); B = sorted(math.exp(sum(rnd.choices(m, k=len(m))) / len(m)) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (math.exp(sum(m) / len(m)), B[100], B[3900])
X = {}
for (g, p, a, s) in list(R):
    if a == "def" and g in "fg" and (g, p, "r", s) in R:
        d, h = R[g, p, a, s], R[g, p, "r", s]; n = tries(g, p, s); x = math.log((gap(p, h[1]) + .01) / (gap(p, d[1]) + .01)); X.setdefault((g, p), {})[s] = x if n else 0.0
        print(g, "%-22s" % p, s, d[1], "->", h[1], "比 %.3f" % math.exp(x), "試し直し", n, "解けた" if d[0] or h[0] else "")
F = {p: v for (g, p), v in X.items() if g == "f" and len(v) == 2}; K = ["momentum1", "blp-ic98", "var-smallemery-m6j6"]; m = lambda v: sum(v.values()) / len(v)
if F:
    B = [m(v) for p, v in F.items() if p not in K]; print("線 F: rococoB10", "%.3f" % math.exp(m(F["rococoB10-011000"])) if "rococoB10-011000" in F else "", "悪くなった", len(B), "問", boot(B) if B else "", "得の 3 問", {p: "%.2f" % math.exp(m(F[p])) for p in K if p in F}, "2 種とも 1.3 倍以上悪い", [p for p in K if p in F and min(F[p].values()) >= T])
Gx = [m(v) for (g, p), v in X.items() if g == "g"]
if Gx: print("線 G:", len(Gx), "問", boot(Gx), "悪い/良い (1.3 倍)", sum(x >= T for x in Gx), sum(x <= -T for x in Gx))
Q = {}; n = [0, 0]
for (g, p, a, s) in list(R):
    if g in ("x1", "q1", "q2") and a == "def" and (g, p, "r", s) in R:
        d, h = R[g, p, a, s], R[g, p, "r", s]; t = tries(g, p, s); Q.setdefault(g, {})[p] = math.log((h[2] + 10) / (d[2] + 10)) if t else 0.0; n[0] += d[0]; n[1] += h[0] if t else d[0]
        if d[0] != h[0]: print("  解けた数の違い", g, p, d, h, "試し直し", t)
for g, v in Q.items(): print("線 H", g, len(v), boot(list(v.values())), {p: "%.2f" % math.exp(x) for p, x in v.items() if abs(x) > T})
if Q: print("線 H: 並びの平均", boot([sum(Q[g][p] for g in Q if p in Q[g]) / sum(p in Q[g] for g in Q) for p in {p for v in Q.values() for p in v}]), "解けた数 既定/r", n)
