"""線 E: 減った 2 走の種 2〜6 (ed.out)"""
import math
R = {}
for l in open("/home/user/p20/ed.out"):
    w = l.split(); p, a, s = w[0][3:].rsplit("_", 2); R[p, a, s] = (w[1] == "optimal", float(w[5]) if w[1] == "optimal" else 300.0, w[2])
X = []; n = [0, 0]
for p in sorted({k[0] for k in R}):
    x = [math.log((R[p, "hs", f"s{s}"][1] + 10) / (R[p, "def", f"s{s}"][1] + 10)) for s in range(2, 7)]; X += x
    c = [sum(R[p, a, f"s{s}"][0] for s in range(2, 7)) for a in ("def", "hs")]; n = [n[0] + c[0], n[1] + c[1]]
    print(p, "解けた数 既定/HS", c, "比 %.3f" % math.exp(sum(x) / 5), [(R[p, "def", f"s{s}"][1:], R[p, "hs", f"s{s}"][1:]) for s in range(2, 7)])
print("線 E: 解けた数", n, "比 %.3f" % math.exp(sum(X) / len(X)))
