"""root.py の結果の表: python3 rootsum.py <結果.jsonl …> — 問題ごとに、根の終わりの下界が残りの何 % を閉じたか (腕ごと・種ごと)、秒、根の LP"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]
sol = {**json.load(open(W / "analysis/coll2017_20261219/solu.json")), **json.load(open(W / "analysis/rel240g_20261228/solu.json"))}
R = {(r["p"], r["arm"], r["seed"]): r for f in sys.argv[1:] for r in map(json.loads, open(f))}; A = list(dict.fromkeys(k[1] for k in R))
for p in dict.fromkeys(k[0] for k in R):
    o = sol.get(p, {}).get("value"); S = sorted({k[2] for k in R if k[0] == p}); base = next((R[p, a, s]["res"].get("root_lp_value") for a in A for s in S if (p, a, s) in R and R[p, a, s]["res"].get("root_lp_value") is not None), None); t = []
    for a in A:
        c = []
        for s in S:
            d = R.get((p, a, s), {}).get("res") or {}; b = d.get("root_bound")
            if d.get("status") in ("optimal", "infeasible"): c.append("解")
            elif b is None: c.append("-")
            elif o is None or base is None or abs(o - base) < 1e-9 * (1 + abs(o)): c.append(f"{b:.6g}")
            else: c.append(f"{100 * (b - base) / (o - base):.1f}")
        t.append(f"{a} {'/'.join(c)} ({sum(R[p, a, s]['sec'] for s in S if (p, a, s) in R) / max(1, len(S)):.1f}s LP {next((R[p, a, s]['res'].get('root_lp_value') for s in S if (p, a, s) in R), None)})")
    print(f"{p:30s} " + " | ".join(t))
