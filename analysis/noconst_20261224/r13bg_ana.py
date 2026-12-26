"""大きい問題の 4T 120 秒 (GU3W の台、版 c55b8ebf4e): python3 r13bg_ana.py res_r13b_t4.jsonl res_r13c_t4.jsonl。bgx20 = 20 個だけ、bgnew = 20 個 + 13 個。どれも最小化。"""
import collections, json, math, sys
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["seed"], r["tag"]] = r["result"]
g = lambda v: "—" if v is None or abs(v) > 1e19 else "%.7g" % v
for p in dict.fromkeys(k[0] for k in R):
    c = collections.Counter(); d = []; b = [0, 0]; n = 0
    for s in sorted({k[1] for k in R if k[0] == p}):
        x, y = R[p, s, "bgx20"], R[p, s, "bgnew"]; o, q = x.get("objective"), y.get("objective"); n += 1
        if o is not None and q is not None: c["同じ" if abs(o - q) <= 1e-6 * max(1, abs(o)) else "よい" if q < o else "悪い"] += 1; d.append((q - o) / max(1, abs(o)))
        rb = [z.get("root_bound") for z in (x, y)]
        if p == "app1-2": b = [b[i] + (rb[i] is not None and rb[i] > -100) for i in (0, 1)]
        print("%s 種 %d %s/%s 解 %s → %s 下界 %s → %s 根の下界 %s → %s 秒 %.1f → %.1f" % (p, s, x["status"], y["status"], g(o), g(q), g(x.get("bound")), g(y.get("bound")), g(rb[0]), g(rb[1]), x["time"], y["time"]))
    print("==", p, n, "種", dict(c), "平均の差 %+.2f%%" % (100 * sum(d) / len(d)) if d else "", "根の下界 > -100: %d → %d" % tuple(b) if p == "app1-2" else "")
