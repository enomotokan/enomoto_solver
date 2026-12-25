"""大きい LP の集計: python3 ana_biglp.py [出力.jsonl] [腕,...]
比は最初に書いた腕に対して。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
F = sys.argv[1] if len(sys.argv) > 1 else D / "res_biglp.jsonl"
A = sys.argv[2].split(",") if len(sys.argv) > 2 else ["def", "b1", "nx", "nxs", "xb", "short"]
T = {}
for l in open(F):
    r = json.loads(l); T.setdefault(r["p"], {}).setdefault(r["a"], []).append(r)
L = {a: [] for a in A}
for p, q in T.items():
    print(p)
    for a in A:
        R = q.get(a, [])
        if not R: continue
        ok = [r for r in R if r["status"] == "optimal"]
        print("  %-6s" % a, " ".join("%.1f" % r["t"] if r["status"] == "optimal" else r["status"] for r in R), "| 反復", sorted({sum(r["iters"]) for r in ok}), "| 目的値", sorted({r["obj"] for r in ok}))
        d = [r["t"] for r in q.get(A[0], []) if r["status"] == "optimal"]
        if ok and d: L[a].append(math.log(sum(r["t"] for r in ok) / len(ok) / (sum(d) / len(d))))
for a in A:
    if L[a]: print(a, len(L[a]), "問の平均の比の幾何平均 %.3f" % math.exp(sum(L[a]) / len(L[a])))
