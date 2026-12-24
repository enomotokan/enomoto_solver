#!/usr/bin/env python3
"""neos5 の 4T: 分枝の束 (8 文字) から 1 文字ずつ抜いた形 (m_文字)・束 (new)・前の形 (old)。使い方: cmp.py 結果.jsonl
同じ種を 2 回ずつ走らせてあり (r1・r2)、同じ形どうしの揺れが見える。比は (秒 + 10) の幾何平均で、区間は種と回をまとめて引き直す 95%。"""
import json, math, random, sys
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); rep, a = r["tag"][2:].split("_", 1); x = r["result"]
    R[a, r["seed"], rep] = (min(x["time"], r["tl"]) if x.get("status") == "optimal" else r["tl"], x.get("nodes"), x.get("objective"), x.get("status"))
K = sorted({k[1:] for k in R}); A = ["old", "new"] + sorted({k[0] for k in R} - {"old", "new"})
def g(a, b):
    v = [math.log((R[(a, *k)][0] + 10) / (R[(b, *k)][0] + 10)) for k in K if (a, *k) in R and (b, *k) in R]
    if not v: return "-"
    rnd = random.Random(0); m = sorted(sum(rnd.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return "%.2f [%.2f, %.2f]" % (math.exp(sum(v) / len(v)), math.exp(m[100]), math.exp(m[3899]))
print("種・回:", " ".join("%d%s" % k for k in K))
for a in A:
    q = [R.get((a, *k)) for k in K]
    print("%-5s 秒 %s | 万ノード %s | ÷old %s | ÷new %s" % (a, " ".join("%6.1f" % x[0] if x else "     -" for x in q), " ".join("%5.1f" % (x[1] / 1e4) if x else "    -" for x in q), g(a, "old"), g(a, "new")))
print("目的値:", sorted({round(x[2], 6) for x in R.values() if x[2] is not None}), "状態:", sorted({x[3] for x in R.values()}))
