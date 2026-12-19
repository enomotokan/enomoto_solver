"""res.jsonl の集計 (analysis/lpstrong_20261218 の段 1)。リポジトリの根から: python3 analysis/lpstrong_20261218/agg.py [--all]
各問題で、前処理の後の LP の値 (当方・HiGHS・SCIP) が元の LP から最適値までの差をどれだけ詰めたか (closed = (v - raw) / (opt - raw)、
最大化は向きを入れ替える) を出し、当方が HiGHS か SCIP に負けている問題を差の大きい順に並べる。
最適値は MIPLIB 2017 の solu (v37、=opt= か =best=)。値の状態が Optimal (SCIP は nodelimit・optimal) でない値は使わない。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
opt = {}
for l in open(WT / "analysis/instsets_20261203/raw/miplib2017-v37.solu"):
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="):
        opt[t[1]] = float(t[2])
OK = {"ours": ("Optimal",), "highs": ("Optimal",), "scip": ("nodelimit", "optimal")}


def closed(r, k):
    v, raw, z = r.get(k), r["raw"], opt.get(r["problem"])
    if v is None or z is None or r.get(k + "_st") not in OK[k] or r["raw_st"] != "Optimal":
        return None
    s = -1 if r["max"] else 1
    den = s * (z - raw)
    if den <= 1e-9 * max(1.0, abs(z)):
        return None
    return s * (v - raw) / den


R = [json.loads(l) for l in open(D / "res.jsonl")]
rows = []
for r in R:
    c = {k: closed(r, k) for k in OK}
    rows.append((r["problem"], c))
have = [x for x in rows if x[1]["ours"] is not None]
print(f"問題 {len(R)}、元の LP と最適値に差があり当方の値が使える問題 {len(have)}")
for k in ("highs", "scip"):
    both = [x for x in have if x[1][k] is not None]
    w = sum(1 for _, c in both if c[k] > c["ours"] + 0.01)
    l = sum(1 for _, c in both if c[k] < c["ours"] - 0.01)
    print(f"  {k}: 比べられる {len(both)}、当方より 1% 以上詰めた {w}、当方の方が 1% 以上詰めた {l}")
print("\n当方が負けている問題 (closed の差が 0.01 以上、差の大きい順):")
print(f"{'問題':32s} {'当方':>7s} {'HiGHS':>7s} {'SCIP':>7s}")
lose = []
for p, c in have:
    best = max([c[k] for k in ("highs", "scip") if c[k] is not None], default=None)
    if best is not None and best > c["ours"] + 0.01:
        lose.append((best - c["ours"], p, c))
f = lambda v: "   -   " if v is None else f"{v:7.3f}"
for d, p, c in sorted(lose, reverse=True):
    print(f"{p:32s} {f(c['ours'])} {f(c['highs'])} {f(c['scip'])}")
if "--all" in sys.argv:
    print("\n使えない値:")
    for r in R:
        bad = [k for k in OK if r.get(k + "_st") not in OK[k]]
        if bad or r["raw_st"] != "Optimal":
            print(r["problem"], r["raw_st"], {k: r.get(k + "_st") for k in OK})
