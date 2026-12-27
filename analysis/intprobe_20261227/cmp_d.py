"""根の LP の値 (カット前 / カット後) を札ごとに比べる。python3 cmp_d.py res_d.jsonl d_def 札..."""
import json, sys
R = {(r["problem"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}; d, T = sys.argv[2], sys.argv[3:]
rel = lambda a, b: None if a is None or b is None else (b - a) / max(1, abs(a))
s = lambda v: "   -    " if v is None else f"{100*v:+8.4f}%"
print("問題 | 既定のカット前・後 |", " | ".join(f"{t}: 締まり(費用あり/なし) 前 後" for t in T))
C = {t: [0, 0, 0, 0, 0] for t in T}
for p in sorted({k[0] for k in R}):
    x = R[p, d]; o = []
    for t in T:
        y = R.get((p, t))
        if not y: o.append("なし"); continue
        c = sum(float(e[1]) != 0 for e in y["a_cols"]); import re
        c = sum(int(re.search(r"tightened (\d+) with", l)[1]) for l in y["a"]); z = sum(int(re.search(r"cost \+ (\d+) without", l)[1]) for l in y["a"])
        u, v = rel(x["lp"], y["lp"]), rel(x["cut"], y["cut"]); e = 1e-7
        k = C[t]; k[0] += c + z > 0; k[1] += u is not None and u > e; k[2] += u is not None and u < -e; k[3] += v is not None and v > e; k[4] += v is not None and v < -e
        o.append(f"{c}/{z} {s(u)} {s(v)}")
    print(p, "|", x["lp"], x["cut"], x["end"], "|", " | ".join(o))
for t in T: print(t, "締まった問題 %d | カット前の LP が上がった %d 下がった %d | カット後 上がった %d 下がった %d" % tuple(C[t]))
