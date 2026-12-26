"""mipfull.jsonl の表 (既定 d と LCGZERO=l): python mftab.py。600 秒以内に終わったものだけを解けたと数える"""
import json, math, os
W = os.path.dirname(os.path.abspath(__file__)); D = {}
for r in map(json.loads, open(f"{W}/mipfull.jsonl")): D.setdefault(r["name"], {})[r["arm"]] = r
ok = lambda r: r["status"] in ("optimal", "infeasible") and r["time"] <= 600
g = lambda r: f"{r['status']} {r.get('time')} 秒・解 {r.get('obj')}・下界 {r.get('bound')}・{r.get('nodes')} ノード"
L = []; print("| 問題 | 既定 | LCGZERO=l |\n|---|---|---|")
for p, d in D.items():
    print(f"| {p} | {g(d['d']) if 'd' in d else '-'} | {g(d['l']) if 'l' in d else '-'} |")
    if len(d) == 2: L.append((math.log((min(d["l"].get("time", 600), 600) + 1) / (min(d["d"].get("time", 600), 600) + 1)), ok(d["d"]), ok(d["l"])))
for n, X in (("全部", L), ("どちらかが解けた", [x for x in L if x[1] or x[2]])):
    l = [x[0] for x in X]; m = sum(l) / len(l); s = math.sqrt(sum((x - m) ** 2 for x in l) / (len(l) - 1) / len(l)); print(f"\n{n} {len(l)} 問: (秒+1) の比 {math.exp(m):.3f} [{math.exp(m - 2.1 * s):.3f}, {math.exp(m + 2.1 * s):.3f}]、解けた数 {sum(x[1] for x in X)} → {sum(x[2] for x in X)}")
