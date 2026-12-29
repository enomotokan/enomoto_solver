"""python3 sum.py [段 ...]: 先端 ÷ 0.3.8 の比 (並びを単位、4T は種を平均)。t 分布の 95% 区間と判定、答えの照合。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent; SOL = {l.split()[1]: float(l.split()[2]) for l in open(D.parents[1] / "scripts/miplib2017-v31.solu") if l.startswith("=opt=")}
TQ = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306}
ok = lambda r: r["result"]["status"] == "optimal"; sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]; nod = lambda r: max(1, r["result"].get("nodes") or 0)
F = {"秒": sec, "秒+10": lambda r: sec(r) + 10, "ノード": nod, "秒/ノード": lambda r: sec(r) / nod(r)}
def ci(v):
    n = len(v); m = sum(v) / n
    if n < 2: return math.exp(m), 0, math.inf
    h = TQ[n] * math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1) / n); return math.exp(m), math.exp(m - h), math.exp(m + h)
for st in sys.argv[1:] or ["1t", "4t"]:
    if not (D / f"res_{st}.jsonl").exists(): continue
    R = {}
    for r in map(json.loads, open(D / f"res_{st}.jsonl")):
        R.setdefault(r["problem"], {}).setdefault((r["order"], r["seed"]), {})[r["arm"]] = r
        z = SOL[r["problem"]]; o = r["result"].get("objective"); b = r["result"].get("bound")
        if not ok(r) or abs(o - z) > 1e-6 * abs(z) or (b is not None and b > z + 1e-6 * abs(z)): print("  照合", st, r["problem"], r["order"], r["seed"], r["arm"], r["result"]["status"], o, b, "MIPLIB", z)
    for p, v in R.items():
        print(f"== {st} {p}: {len(v)} 対")
        for (q, s), a in v.items(): print(f"   {q} 種{s}: {sec(a['v038']):6.1f} → {sec(a['tip']):6.1f} 秒 (比 {sec(a['tip'])/sec(a['v038']):.2f})  ノード {nod(a['v038'])} → {nod(a['tip'])}")
        for name, f in F.items():
            g = {}
            for (q, s), a in v.items(): g.setdefault(q, []).append(math.log(f(a["tip"]) / f(a["v038"])))
            m, lo, hi = ci([sum(x) / len(x) for x in g.values()]); print(f"   {name}の比 {m:.3f} [{lo:.3f}, {hi:.3f}]" + ((" → " + ("退行" if m >= 1.2 and lo > 1 else "揺れ")) if name == "秒" else ""))
