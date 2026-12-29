"""今の形の種 2 を揺れの物差しにする: python3 noise.py roots.jsonl  (種 1 の今に対する、種 2 の今と「前だけ」の良し悪しを、同じ問題で並べる)"""
import json, math, sys
D = {}
for d in map(json.loads, open(sys.argv[1])): D[d["p"], d["arm"]] = d
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)); R = {}
for p, a in D:
    n, s, f = (D.get((p, x), {}) for x in ("0x", "0x_s2", "fx"))
    if a != "fx" or not all("e" in d for d in (n, s, f)): continue
    def cmp(d, n=n):
        g0, g1 = n["e"][0] - n["b"][0], d["e"][0] - n["b"][0]; tol = 1e-4 * max(1, abs(n["b"][0]))
        c = (g1 > 1.05 * g0 and g1 > g0 + tol) - (g1 < 0.95 * g0 and g1 < g0 - tol)
        return c, (d["e"][1] - d["b"][1]) / max(n["e"][1] - n["b"][1], 1)
    R[p] = (cmp(s), cmp(f), any(q["added"] for q in f.get("stages", [])))
for nm, P in (("全部", list(R)), ("段が足した問題", [p for p in R if R[p][2]])):
    for i, a in enumerate(("種 2 の今", "前だけ")):
        v = [R[p][i] for p in P]; l = [abs(math.log(w)) for _, w in v]
        print(f"| {nm} | {a} | {len(v)} | {sum(c > 0 for c, _ in v)} / {sum(c < 0 for c, _ in v)} | {gm([w for _, w in v]):.3f} | {math.exp(sorted(l)[len(l) // 2]):.3f} |")
P = [p for p in R if R[p][2]]; print("前だけが悪い問題のうち種 2 も悪い:", [p for p in P if R[p][1][0] < 0 and R[p][0][0] < 0], "/", sum(R[p][1][0] < 0 for p in P)); print("前だけが良い問題のうち種 2 も良い:", [p for p in P if R[p][1][0] > 0 and R[p][0][0] > 0], "/", sum(R[p][1][0] > 0 for p in P))
