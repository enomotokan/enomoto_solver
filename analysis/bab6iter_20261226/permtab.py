"""並び 3 通り (×1・q1・q2) の平均: python3 permtab.py <スレッド> <結果.jsonl>…  種 1 だけを使う。
行が消えない並び・測らなかった問題は比 1。問題ごとに 3 通りの対数を平均し、58 問で平均 (幅 = 2 標準誤差)。"""
import json, math, re, statistics as st, sys
th = int(sys.argv[1]); R = {}
for f in sys.argv[2:]:
    for l in open(f):
        r = json.loads(l)
        if r["th"] == th and r["seed"] == 1:
            m = re.match(r"(.+?)(?:_q([12]))?$", r["problem"]); R[m[1], int(m[2] or 0), r["tag"]] = r
T = lambda r: r["result"]["time"]; ok = lambda r: r["result"]["status"] in ("optimal", "infeasible")
def mean(x): m, s = st.mean(x), 2 * st.stdev(x) / len(x) ** .5; return "%.3f [%.3f, %.3f]" % tuple(math.exp(v) for v in (m, m - s, m + s))
print("行", len(R), "crash", sum("crash" in r["result"]["status"] for r in R.values()), "警告", sum(bool(r["result"].get("warn")) for r in R.values()))
K = sorted({k[:2] for k in R if k[:2] + ("rdef",) in R and k[:2] + ("rdc",) in R}); P = sorted({k[0] for k in K})
for nm, g in (("秒", lambda r: T(r) + 1), ("手間", lambda r: (r["work"] or 0) + 1)):
    L = {k: math.log(g(R[k + ("rdc",)]) / g(R[k + ("rdef",)])) for k in K}
    for q in range(3): x = [v for k, v in L.items() if k[1] == q]; print(nm, "×1 q1 q2".split()[q], len(x), "該当だけ", mean(x), "| 58 問", mean(x + [0.0] * (58 - len(x)))) if len(x) > 1 else None
    a = [sum(L.get((p, q), 0.0) for q in range(3)) / 3 for p in P]; print(nm, "3 通りの平均", len(P), "該当だけ", mean(a), "| 58 問", mean(a + [0.0] * (58 - len(a))))
print("解けた", sum(ok(R[k + ("rdef",)]) for k in K), "→", sum(ok(R[k + ("rdc",)]) for k in K), "/", len(K))
for p in P:
    c = []
    for q in range(3):
        if (p, q) not in K: c.append("-"); continue
        a, b = R[p, q, "rdef"], R[p, q, "rdc"]; u, v = a["result"], b["result"]
        if ok(a) and ok(b) and abs(u["objective"] - v["objective"]) > 1e-6 * max(1, abs(u["objective"])): print("値の食い違い", p, q)
        c.append("%.1f → %.1f" % (T(a), T(b)) if ok(a) or ok(b) else "%.7g/%s → %.7g/%s" % (u["bound"], u["objective"], v["bound"], v["objective"]))
    print("|", p, "|", " | ".join(c), "|")
