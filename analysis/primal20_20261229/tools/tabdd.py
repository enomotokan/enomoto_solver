"""既定化の前の確かめの集計: dd.out。def = HEURSHARE=0 (前の形)、hs = 新しい既定"""
import math, random
R = {}
for l in open("/home/user/p20/dd.out"):
    w = l.split(); g, r = w[0][3:].split("_", 1); p, a = r.rsplit("_", 1); R[g, p, a] = (w[1] == "optimal", float(w[5]) if w[1] == "optimal" else 300.0, w[2:4])
P = [p for (g, p, a) in R if g == "p" and a == "def" and ("p", p, "hs") in R]
for p in [p for (g, p, a) in R if g == "u" and a == "def" and ("u", p, "hs") in R]: print(p, R["u", p, "def"][2], "->", R["u", p, "hs"][2])
x = {p: math.log((R["p", p, "hs"][1] + 10) / (R["p", p, "def"][1] + 10)) for p in P}; m = list(x.values()); rnd = random.Random(0)
if m:
    B = sorted(math.exp(sum(rnd.choices(m, k=len(m))) / len(m)) for _ in range(4000))
    print("P58", len(P), "比 %.3f [%.3f, %.3f]" % (math.exp(sum(m) / len(m)), B[100], B[3900]), "解けた数 =0/新", sum(R["p", p, "def"][0] for p in P), sum(R["p", p, "hs"][0] for p in P), {p: ("%.2f" % math.exp(v), R["p", p, "def"][1], R["p", p, "hs"][1]) for p, v in x.items() if abs(v) > math.log(1.2)})
