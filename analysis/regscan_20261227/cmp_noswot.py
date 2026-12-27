"""腕の比べ: python3 cmp_noswot.py res.jsonl [並びの下限]。(秒+10) とノードの比の幾何平均、95% は並びごとの bootstrap"""
import json, math, random, sys
lo = int(sys.argv[2]) if len(sys.argv) > 2 else 0
R = {}
for r in map(json.loads, open(sys.argv[1])):
    if r.get("perm", 0) >= lo: R.setdefault(r["arm"], {})[r.get("perm", 0)] = (min(r["tl"], r["result"]["time"] or r["tl"]), r["result"]["nodes"])
random.seed(1)
for a, b in (("new", "old"), ("new@all", "old"), ("new@y5_t", "new"), ("new@g05", "new"), ("new@all", "new"), ("new@y5_t", "old")):
    if a not in R or b not in R: continue
    P = sorted(set(R[a]) & set(R[b])); o = [f"{a}/{b} 並び {len(P)}"]
    for X in ([math.log((R[a][p][0] + 10) / (R[b][p][0] + 10)) for p in P], [math.log(R[a][p][1] / R[b][p][1]) for p in P]):
        B = sorted(sum(random.choices(X, k=len(X))) / len(X) for _ in range(10000))
        o.append("%.2f [%.2f, %.2f]" % tuple(math.exp(v) for v in (sum(X) / len(X), B[250], B[9749])))
    print(" | ".join(o), "| 遅い並び", sum(R[a][p][0] > R[b][p][0] for p in P))
