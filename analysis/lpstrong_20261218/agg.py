"""res.jsonl の集計 (analysis/lpstrong_20261218 の段 1)。リポジトリの根から: python3 analysis/lpstrong_20261218/agg.py [--all]
各問題で、前処理の後の LP の値 (当方・HiGHS・SCIP) が元の LP から最適値までの差をどれだけ詰めたか (closed = (v - raw) / (opt - raw)、
最大化は向きを入れ替える) を出し、当方が HiGHS か SCIP に負けている問題を差の大きい順に並べる。
最適値は MIPLIB 2017 の solu (v37、=opt= か =best=)。値の状態が Optimal (SCIP は nodelimit・optimal) でない値は使わない。
当方の値は res_ours2.jsonl (ours2.py、クリーク行の拡張と ROWCLEAN の後) があればそれを使い、表には前処理の直後 (res.jsonl の ours) も並べる。
ただし ours2 は、書き出した問題の列の数が前処理の直後 (pre/<問題>.ours.mps) とそろう問題だけで使う (`ncols_ours` = `ncols_ours2`)。
そろわない 15 問は、成分に分けた子の問題などが同じファイルに上書きされたもの (academictimetablesmall は 1 列) か、固定した列を消して
定数項が `offset` に入らない形 (seymour) で、値が比べられないので前処理の直後の値を使う。
closed が 1 を 0.001 より多く越える値 (根の下界が最適値を越える。SCIP の根の値で起きる) は使わない。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
opt = {}
for l in open(WT / "analysis/instsets_20261203/raw/miplib2017-v37.solu"):
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="):
        opt[t[1]] = float(t[2])
OK = {"ours0": ("Optimal",), "ours": ("Optimal",), "sym": ("Optimal",), "highs": ("Optimal",), "scip": ("nodelimit", "optimal")}


def closed(r, k):
    v, raw, z = r.get(k), r["raw"], opt.get(r["problem"])
    if v is None or z is None or r.get(k + "_st") not in OK[k] or r["raw_st"] != "Optimal":
        return None
    s = -1 if r["max"] else 1
    den = s * (z - raw)
    if den <= 1e-9 * max(1.0, abs(z)):
        return None
    c = s * (v - raw) / den
    return c if c <= 1.001 else None


R = [json.loads(l) for l in open(D / "res.jsonl")]
O2 = {}
if (D / "res_ours2.jsonl").exists():
    O2 = {r["problem"]: r for r in map(json.loads, open(D / "res_ours2.jsonl"))}
# res_ours3.jsonl (ours3.py、12-19 に書き出しを直した後): d2 があればそれを当方の値に、d3 (対称性の行の後) を sym に使う
O3 = {}
if (D / "res_ours3.jsonl").exists():
    O3 = {r["problem"]: r for r in map(json.loads, open(D / "res_ours3.jsonl"))}
for r in R:
    r["ours0"], r["ours0_st"] = r["ours"], r["ours_st"]
    o2 = O2.get(r["problem"])
    o3 = O3.get(r["problem"])
    if o3 and o3.get("d2_st") == "Optimal":
        r["ours"], r["ours_st"] = o3["d2"], o3["d2_st"]
        if o3.get("d3_st") == "Optimal":
            r["sym"], r["sym_st"] = o3["d3"], o3["d3_st"]
    elif o2 and o2.get("ncols_ours") is not None and o2["ncols_ours"] == o2.get("ncols_ours2") and o2.get("ours2_off") is not None:
        r["ours"], r["ours_st"] = o2["ours2"], o2["ours2_st"]
    else:
        r["fallback"] = True
rows = []
for r in R:
    c = {k: closed(r, k) for k in OK}
    rows.append((r["problem"] + ("*" if r.get("fallback") else ""), c))
have = [x for x in rows if x[1]["ours"] is not None]
print(f"問題 {len(R)}、元の LP と最適値に差があり当方の値が使える問題 {len(have)}")
for k in ("highs", "scip"):
    both = [x for x in have if x[1][k] is not None]
    w = sum(1 for _, c in both if c[k] > c["ours"] + 0.01)
    l = sum(1 for _, c in both if c[k] < c["ours"] - 0.01)
    print(f"  {k}: 比べられる {len(both)}、当方より 1% 以上詰めた {w}、当方の方が 1% 以上詰めた {l}")
# 対称性の行の後 (sym) で比べ直す (SCIP の根は対称性の制約を含む)
for k in ("highs", "scip"):
    both = [x for x in have if x[1][k] is not None and x[1]["sym"] is not None]
    w = sum(1 for _, c in both if c[k] > c["sym"] + 0.01)
    l = sum(1 for _, c in both if c[k] < c["sym"] - 0.01)
    print(f"  {k} (当方は対称性の行の後): 比べられる {len(both)}、当方より 1% 以上詰めた {w}、当方の方が 1% 以上詰めた {l}")
print("\n当方が負けている問題 (closed の差が 0.01 以上、差の大きい順、* は前処理の直後の値で代わりにした問題):")
print(f"{'問題':32s} {'直後':>7s} {'当方':>7s} {'対称後':>7s} {'HiGHS':>7s} {'SCIP':>7s}")
lose = []
for p, c in have:
    best = max([c[k] for k in ("highs", "scip") if c[k] is not None], default=None)
    if best is not None and best > c["ours"] + 0.01:
        lose.append((best - c["ours"], p, c))
f = lambda v: "   -   " if v is None else f"{v:7.3f}"
for d, p, c in sorted(lose, reverse=True):
    print(f"{p:32s} {f(c['ours0'])} {f(c['ours'])} {f(c['sym'])} {f(c['highs'])} {f(c['scip'])}")
print("\n当方が HiGHS より 1% 以上詰めた問題 (* は前処理の直後の値で代わりにした問題):")
print(" ".join(f"{p}({c['ours']:.3f}/{c['highs']:.3f})" for p, c in have if c["highs"] is not None and c["highs"] < c["ours"] - 0.01))
if "--all" in sys.argv:
    print("\n使えない値:")
    for r in R:
        bad = [k for k in OK if r.get(k + "_st") not in OK[k] or (closed(r, k) is None and r.get(k) is not None and r["raw_st"] == "Optimal" and r["problem"] in opt)]
        if bad or r["raw_st"] != "Optimal":
            print(r["problem"], r["raw_st"], {k: r.get(k + "_st") for k in OK})
