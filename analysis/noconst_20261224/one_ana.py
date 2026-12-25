"""35 個の形から束・値を戻したときの 1T の手間 (TICKS の total): python3 one_ana.py res_one_t1.jsonl。x35n に対する比 (1 未満 = 戻すと軽くなる)、種ごとの値と相乗平均。"""
import collections, gzip, json, math, re, sys
L = "../removeC_20261224/logs/"; R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["problem"], r["tag"], r["seed"]] = r["result"]
def tk(p, t, s): return int(re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"{L}{t}_{p}_s{s}.log.gz", "rt").read(), re.M)[-1])
for p in dict.fromkeys(k[0] for k in R):
    S = sorted({k[2] for k in R if k[0] == p}); print("##", p, "種", S)
    for t in dict.fromkeys(k[1] for k in R if k[0] == p):
        v = [(s, math.log(tk(p, t, s) / tk(p, "x35n", s)), R[p, t, s]) for s in S if (p, t, s) in R and (p, "x35n", s) in R]
        if v: print("%-9s %.3f  " % (t, math.exp(sum(x[1] for x in v) / len(v))), " ".join("%.2f(%s%s)" % (math.exp(d), r["nodes"], "" if r["status"] == "optimal" else "!") for s, d, r in v))
