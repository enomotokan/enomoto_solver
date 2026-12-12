"""plan2 の結果を def と crb で並べる。使い方: python summ2.py res_x.jsonl [...]"""
import json, sys, math
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        if l.strip():
            r = json.loads(l); R[(f, r["problem"], r["threads"], r["tag"])] = r
keys = sorted({(f, p, t) for (f, p, t, g) in R})
for t in sorted({k[2] for k in keys}):
    rows = [(f, p) for (f, p, tt) in keys if tt == t and (f, p, t, "def") in R and (f, p, t, "crb") in R]
    sd = sc = 0; lr = []; lp = []; diff = []
    for f, p in rows:
        a, b = R[(f, p, t, "def")]["result"], R[(f, p, t, "crb")]["result"]
        sd += a["status"] == "optimal"; sc += b["status"] == "optimal"
        tl = R[(f, p, t, "def")]["tl"]
        lr.append(math.log(max(b["time"], 1) / max(a["time"], 1)))
        if a.get("root_lp_time") is not None and b.get("root_lp_time") is not None:
            lp.append((p, a["root_lp_time"], b["root_lp_time"]))
        if a["status"] != b["status"] or abs(b["time"] - a["time"]) > max(2, 0.2 * a["time"]) or a.get("objective") != b.get("objective"):
            diff.append(f"  {p}: def {a['status']} {a.get('objective')} {a['time']:.1f}s 根LP {a.get('root_lp_time') or 0:.2f}s / crb {b['status']} {b.get('objective')} {b['time']:.1f}s 根LP {b.get('root_lp_time') or 0:.2f}s")
    n = len(rows)
    print(f"{t}T: {n} 問, 解けた数 def {sd} crb {sc}, 時間の幾何平均比 (各 1 秒で下打ち) crb/def = {math.exp(sum(lr)/n):.3f}")
    print(f"  根の LP の秒の和: def {sum(x[1] for x in lp):.2f} crb {sum(x[2] for x in lp):.2f}")
    big = sorted(lp, key=lambda x: -abs(x[2] - x[1]))[:5]
    print("  根の LP の差の大きい順:", ", ".join(f"{p} {a:.2f}→{b:.2f}" for p, a, b in big))
    print("\n".join(diff))
