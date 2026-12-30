"""ROLEWOPEN の集計: rw.out → 16 問 × 種の秒+10 の比 (測らない 42 問は比 1 として 58 問の比)・解けた数"""
import math, random, collections
R = {}
for l in open("/home/user/p20/rw.out"):
    w = l.split(); p, a, s = w[0][7:].rsplit("_", 2); R[p, a, s] = (w[1] == "optimal", float(w[5]) if w[1] == "optimal" else 300.0, w[2] if len(w) > 2 else "")
q = collections.defaultdict(dict); n = [0, 0]
for (p, a, s) in sorted(R):
    if a == "def" and (p, "rw", s) in R:
        d, r = R[p, a, s], R[p, "rw", s]; q[p][s] = (r[1] + 10) / (d[1] + 10); n[0] += d[0]; n[1] += r[0]
for p, v in q.items(): print(p, {s: "%.2f" % x for s, x in v.items()}, [(R[p, "def", s][1], R[p, "rw", s][1]) for s in v])
m = [sum(math.log(x) for x in v.values()) / len(v) for v in q.values()] + [0.0] * (58 - len(q)); rnd = random.Random(0)
B = sorted(math.exp(sum(rnd.choices(m, k=58)) / 58) for _ in range(4000))
print("解けた数 既定/RW", n, "58 問の比 %.3f [%.3f, %.3f]" % (math.exp(sum(m) / 58), B[100], B[3900]), "全種 1.3 倍以上遅い", [p for p, v in q.items() if min(v.values()) >= 1.3], "速い", [p for p, v in q.items() if max(v.values()) <= 1 / 1.3])
