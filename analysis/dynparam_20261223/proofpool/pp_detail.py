"""実走の細かい比べ: ノード数・限界・同じ道筋 (解けてノード数が同じ) の組を 1 とみた時間の比。
使い方: python3 proofpool/pp_detail.py <res.jsonl> [札の末尾 例 _t4]"""
import json, math, sys
suf = sys.argv[2] if len(sys.argv) > 2 else ""
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    t = r["tag"]
    if suf and t.endswith(suf): t = t[:-len(suf)]
    R[r["problem"], r["seed"], t[3:]] = r["result"]
def sec(x): return x["time"] if x["status"] == "optimal" else 300.0
print("| 問題 | 種 | def ノード・限界 | half | q |\n|---|---|---|---|---|")
for p, s in sorted({k[:2] for k in R}):
    c = []
    for a in ("def", "half", "q"):
        x = R.get((p, s, a))
        c.append("-" if x is None else f"{x['nodes']} / {x['bound']:.7g}" + ("" if x["status"] == "optimal" else f" ({x['status']}, 解 {x['objective']:.7g})"))
    print(f"| {p} | {s} | " + " | ".join(c) + " |")
for a in ("half", "q"):
    L, M, N, same = [], [], [], 0
    for p, s in sorted({k[:2] for k in R}):
        d, x = R.get((p, s, "def")), R.get((p, s, a))
        if d is None or x is None: continue
        v = math.log((sec(x) + 10) / (sec(d) + 10))
        e = d["nodes"] == x["nodes"] and d["status"] == x["status"] == "optimal"
        same += e
        L.append(v); M.append(0.0 if e else v)
        if d["status"] == x["status"] == "optimal":
            N.append(math.log((x["nodes"] + 100) / (d["nodes"] + 100)))
    g = lambda z: math.exp(sum(z) / len(z)) if z else float("nan")
    print(f"{a}/def: 時間 {g(L):.3f}・同じ道筋 {same} 組を 1 とみて {g(M):.3f}・ノード数 (両方解けた {len(N)} 組) {g(N):.3f}")
