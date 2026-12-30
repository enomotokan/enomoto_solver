"""得の確かめの集計 (README 9.3 節): python3 gain.py res.jsonl ... 。終わりの隙間 |z − z*| / max(|z|, |z*|) (解なしは 1) に 1e-4 を足した幾何平均の比、解けた数、
z* から 1% 以内の最初の解の秒 (時計は clock.py の近似)"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
Z = json.load(open(Path(__file__).resolve().parent.parent / "rel240g_20261228/solu.json")); Q = defaultdict(dict)
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): Q[r["name"], r["seed"]][r["arm"]] = r
def gap(z, b): return 1.0 if z is None else 0.0 if z == b else min(1.0, abs(z - b) / max(abs(z), abs(b)))
L, n, pp = [], [0, 0], defaultdict(list)
for k in sorted(Q):
    if len(Q[k]) < 2: continue
    b = (Z.get(k[0].split("@")[0]) or {}).get("value"); a = [Q[k]["def"], Q[k]["nfig"]]
    if b is None: print(k, "既知の値なし", [(r["status"], r["objective"]) for r in a]); g = None
    else: g = [gap(r["objective"], b) for r in a]; x = math.log((g[1] + 1e-4) / (g[0] + 1e-4)); L.append(x); pp[k[0]].append(x)
    s = [r["status"] in ("optimal", "infeasible") for r in a]; n = [n[i] + s[i] for i in (0, 1)]
    t = [next((c[0] for c in r["inc"] if b is not None and gap(c[1], b) <= 0.01), None) for r in a]
    print(k[0], k[1], "| 隙間", ["%.2e" % v for v in g] if g else "-", "| 終わり", [f"{r['status']} {r['time'] or 0:.0f}s" for r in a], "| 1% の秒", t)
if L:
    P = [sum(v) / len(v) for v in pp.values()]; m = sum(P) / len(P); sd = (sum((x - m) ** 2 for x in P) / max(1, len(P) - 1)) ** .5; h = 1.96 * sd / len(P) ** .5
    print(f"{len(P)} 問 {len(L)} 組: 隙間の比 {math.exp(m):.3f} (95% {math.exp(m-h):.3f}〜{math.exp(m+h):.3f})、解けた 既定 {n[0]} → nfig {n[1]}")
