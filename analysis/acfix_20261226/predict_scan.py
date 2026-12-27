"""固定 0 本の問題で中心を求める手間を、始める前に外せる印があるか (HEAD5 12-27、Ei45): python3 predict_scan.py → 標準出力。
scan240_tip.jsonl と logs_scan/<問題>.log.gz から、根の LP の秒・行・列・非零、被約費用 0 の割合 (LCGGAP の "basic + zero reduced cost / rows")、
中心の秒・-L・固定の数を問題ごとに取り、固定のあった 14 問と固定 0 本の問題で印の分布を比べる。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
R = {json.loads(l)["problem"]: json.loads(l) for l in open(D / "scan240_tip.jsonl")}
rows = []
for p, r in R.items():
    t = gzip.open(D / f"logs_scan/{p}.log.gz", "rt").read()
    g = lambda rx, cast=float: (lambda m: cast(m.group(1)) if m else None)(re.search(rx, t))
    lp = re.search(r"MIP: root LP \S+ \((\d+) iters, ([\d.]+)s\)", t)
    sz = re.search(r"root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", t)
    L = re.findall(r"ACFIX=d: LP bounds global (\w+), dual (\w+), -L (\S+);", t)
    fixed = max([c["fixed"] + c["tight"] for c in r["center"]] or [0])
    sec = sum(c["sec"] for c in r["center"]) + sum(f["sec"] for f in r["fail"])
    rows.append(dict(p=p, fixed=fixed, sec=sec, lp_s=float(lp.group(2)) if lp else None, iters=int(lp.group(1)) if lp else None,
                     m=int(sz.group(1)) if sz else None, n=int(sz.group(2)) if sz else None, nnz=int(sz.group(3)) if sz else None,
                     zrc=g(r"basic \+ zero reduced cost / rows ([\d.]+)"), L=L[0] if L else None, fail=bool(r["fail"])))
W = [x for x in rows if x["fixed"] > 0]; Z = [x for x in rows if x["fixed"] == 0]
def q(v):
    v = sorted(x for x in v if x is not None)
    return f"中央 {v[len(v)//2]:.3g}、25% {v[len(v)//4]:.3g}、75% {v[3*len(v)//4]:.3g} ({len(v)})" if v else "-"
for k in ("sec", "lp_s", "m", "n", "nnz", "zrc"):
    print(f"{k:5s} 働く 14 問: {q([x[k] for x in W])} | 固定 0 本: {q([x[k] for x in Z])}")
print("\n働く 14 問:"); [print(" ", x["p"], x["fixed"], f"中心 {x['sec']:.1f} 秒", f"根 LP {x['lp_s']} 秒", f"zrc {x['zrc']}", x["L"]) for x in sorted(W, key=lambda x: -x["fixed"])]
print("\n固定 0 本で中心 3 秒以上:"); [print(" ", x["p"], f"中心 {x['sec']:.1f} 秒", f"根 LP {x['lp_s']} 秒", f"zrc {x['zrc']}", x["L"], "失敗" if x["fail"] else "") for x in sorted(Z, key=lambda x: -x["sec"]) if x["sec"] >= 3]
# 単純な印: zrc (被約費用 0 の割合) が閾値より大きいときだけ中心を求める
for th in (0.0, 0.05, 0.1, 0.2, 0.5, 1.0):
    keepW = [x for x in W if (x["zrc"] or 0) > th]; keepZ = [x for x in Z if (x["zrc"] or 0) > th]
    print(f"zrc > {th}: 働く問題を残す {len(keepW)}/{len(W)}、固定 0 本で中心を求める {len(keepZ)}/{len(Z)}、その中心の秒 {sum(x['sec'] for x in keepZ):.0f} / {sum(x['sec'] for x in Z):.0f}")
