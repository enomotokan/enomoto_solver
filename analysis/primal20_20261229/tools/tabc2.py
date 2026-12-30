"""線 C2: 24 問 × 種 1・2。札が働かなかった走は比 1。un.out と logs/ を読む"""
import json, math, random, gzip
S = json.load(open("/home/user/enomoto_solver/analysis/rel240g_20261228/solu.json")); R = {}; D = "/home/user/p20/"
for l in open(D + "un.out"):
    w = l.split(); g, r = w[0][3:].split("_", 1); p, a = r.rsplit("_", 1); R[g, p, a] = (w[1], float(w[2]) if len(w) > 2 and w[2] != "None" else None)
gap = lambda p, z: 1.0 if z is None else min(1.0, abs(z - S[p]["value"]) / max(abs(S[p]["value"]), 1e-9))
def role(g, p, a):
    t = gzip.open(f"{D}logs/un_{g}_{p}_{a}.log.gz", "rt", errors="replace").read(); return sum("HEURTRIG" in l and "start:" in l or "HEURSHARE:" in l for l in t.splitlines())
M = {}; raw = {}; n = [0, 0]; T = math.log(1.3)
for p in open(D + "unsel24.txt").read().split():
    for g in ("u", "u2"):
        if (g, p, "def") in R and (g, p, "hs") in R:
            d, h = R[g, p, "def"], R[g, p, "hs"]; x = math.log((gap(p, h[1]) + .01) / (gap(p, d[1]) + .01)); off = role(g, p, "def") + role(g, p, "hs") == 0
            n[0] += d[0] == "optimal"; n[1] += h[0] == "optimal"; raw.setdefault(p, []).append((d[1], h[1], round(math.exp(x), 3), "働かず" if off else "")); M.setdefault(p, []).append(0.0 if off else x)
    print(p, raw.get(p))
def boot(m):
    rnd = random.Random(0); B = sorted(math.exp(sum(rnd.choices(m, k=len(m))) / len(m)) for _ in range(4000)); return "%.3f [%.3f, %.3f]" % (math.exp(sum(m) / len(m)), B[100], B[3900])
F = {p: v for p, v in M.items() if len(v) == 2}
if F: print("線 C2:", len(F), "問", boot([sum(v) / 2 for v in F.values()]), "種 2 だけ", boot([v[1] for v in F.values()]), "解けた数", n, "2 種とも悪い", [p for p, v in F.items() if min(v) >= T], "2 種とも良い", [p for p, v in F.items() if max(v) <= -T])
if F:
    lo = {p: math.exp(sum(sum(v) / 2 for q, v in F.items() if q != p) / (len(F) - 1)) for p in F}; q = max(lo, key=lo.get)
    print("参考: 1 問ずつ除いた比の一番悪い値 %.3f (%s を除く)" % (lo[q], q), "中央値 %.3f" % math.exp(sorted(sum(v) / 2 for v in F.values())[11] / 2 + sorted(sum(v) / 2 for v in F.values())[12] / 2), "2 種の平均が良い/悪い", sum(sum(v) < -1e-6 for v in F.values()), sum(sum(v) > 1e-6 for v in F.values()))
