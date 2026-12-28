"""python3 sum.py [段 ...]: 先端 ÷ 0.3.8 の (秒+10) の幾何平均の比 (時間切れは 300 秒)、95% は問題単位の選び直し 10000 回 (種 1)。
解けた数、大きく動いた問題 (比が 1.5 倍以上か片方だけ解けた)、答えの照合 (MIPLIB の最適値、相対 1e-6 と、0.01% (当方の既定の gap 1e-4) の 2 段。暫定解が最適値より良くないか・下界が最適値を越えないかも)。"""
import json, math, random, sys
from pathlib import Path
D = Path(__file__).resolve().parent; SOL = {l.split()[1]: float(l.split()[2]) for l in open(D.parents[1] / "scripts/miplib2017-v31.solu") if l.startswith("=opt=")}
OBJ_MAX = set(json.load(open(D / "maximize.json"))) if (D / "maximize.json").exists() else set()
ok = lambda r: r["result"]["status"].lower() == "optimal"; sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
def ci(v):
    rnd = random.Random(1); n = len(v); b = sorted(sum(v[rnd.randrange(n)] for _ in v) / n for _ in range(10000)); return f"{math.exp(sum(v)/n):.3f} [{math.exp(b[249]):.3f}, {math.exp(b[9749]):.3f}]"
ALL = {}
for st in sys.argv[1:] or ["4t_x1", "4t_q1", "1t_x1", "1t_q1"]:
    f = D / f"res_{st}.jsonl"
    if not f.exists(): continue
    R = {}
    for r in map(json.loads, open(f)): R.setdefault(r["problem"], {})[r["arm"]] = r
    L = {p: math.log((sec(v["tip"]) + 10) / (sec(v["v038"]) + 10)) for p, v in R.items()}; ALL[st] = L
    print(f"== {st}: {len(R)} 問、版 {sorted({(r['arm'], r['src']) for v in R.values() for r in v.values()})}")
    print("  先端 ÷ 0.3.8", ci(list(L.values())), "| 解けた 0.3.8", sum(ok(v["v038"]) for v in R.values()), "先端", sum(ok(v["tip"]) for v in R.values()), "| どちらかが解けた問題だけ", ci([L[p] for p, v in R.items() if ok(v["v038"]) or ok(v["tip"])]))
    print("  片方だけ解けた: 先端", [p for p, v in R.items() if ok(v["tip"]) and not ok(v["v038"])], "0.3.8", [p for p, v in R.items() if ok(v["v038"]) and not ok(v["tip"])])
    print("  落ち・止まり", [(p, a, r["result"]["status"]) for p, v in R.items() for a, r in v.items() if r["result"]["status"] in ("crash", "hang")])
    for p in sorted(L, key=L.get):
        v = R[p]
        if abs(L[p]) >= math.log(1.5) or ok(v["tip"]) != ok(v["v038"]): print(f"  {p:22} {math.exp(L[p]):.3f} 秒 {sec(v['v038']):.1f} → {sec(v['tip']):.1f} 節点 {v['v038']['result'].get('nodes')} → {v['tip']['result'].get('nodes')} 終わり {v['v038']['result']['status']} → {v['tip']['result']['status']}")
    for p, v in R.items():
        for a, r in v.items():
            x = r["result"]; z = SOL[p]; o, b = x.get("objective"), x.get("bound"); s = max(1, abs(z)); g = -1 if p in OBJ_MAX else 1; w = []
            if ok(r) and (o is None or abs(o - z) > 1e-4 * s): w.append("最適と答えた値が違う")
            elif ok(r) and abs(o - z) > 1e-6 * s: w.append("gap の範囲の差")
            if o is not None and g * (z - o) > 1e-6 * s: w.append("最適値より良い解")
            if b is not None and math.isfinite(b) and g * (b - z) > 1e-6 * s: w.append("下界が最適値を越える")
            if x["status"].lower() in ("infeasible", "unbounded"): w.append(x["status"])
            if w: print("  照合", p, a, w, o, b, "MIPLIB", z)
if len(ALL) > 1:
    PP = set.intersection(*(set(x) for x in ALL.values()))
    print("段の平均 (問題ごとに段を平均)", list(ALL), ci([sum(x[p] for x in ALL.values()) / len(ALL) for p in sorted(PP)]))
