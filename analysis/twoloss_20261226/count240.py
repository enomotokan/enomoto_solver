"""240 問への当たり: HiGHS に負けている問題 (当方 rel240f・HiGHS rel240d、1T、種 1) と、変数上下限を足すと根の界が動く問題 (gapnow_20261223/vbcount、3 種) を重ねる。
閉じ方は gapnow の closed。python3 count240.py"""
import json, sys, glob
from pathlib import Path
from statistics import mean
A = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(A / "gapnow_20261223/vbcount")); sys.argv = sys.argv[:1]
import sum as S
ALL = json.load(open(A / "rel240f_20261223/problems.json"))["all"]
O, H = {}, {}
g = lambda q: sorted(glob.glob(str(A / q)))
# HiGHS は rel240d (分担 → 取り直し) の上に rel240f で取り直した 20 問を重ねる。当方は rel240f だけ
FS = [f for f in g("rel240d_20261209/res_s*.jsonl")] + g("rel240d_20261209/res_retake_*.jsonl") + g("rel240f_20261223/res_*.jsonl")
for f in FS:
    for l in open(f):
        r = json.loads(l)
        if r["seed"] == 1 and (r["cfg"] == "highs_t1" or (r["cfg"] == "def_t1" and "rel240f" in f)): (O if r["cfg"] == "def_t1" else H)[r["problem"]] = r["result"]
sol = lambda x: (x.get("status") or "").lower() == "optimal"
t = lambda x: x["time"] if sol(x) else 600.0
D, N = {}, {}
for s, f in ((1, "res.jsonl"), (2, "res_s2.jsonl"), (3, "res_s3.jsonl")):
    for l in open(A / "gapnow_20261223/vbcount" / f):
        r = json.loads(l)
        if r["problem"] not in ALL or "vb" not in r: continue
        if s == 1: N[r["problem"]] = r["vb"].get("added_all")
        if "def" in r and all(r[a]["status"] != "time_limit" for a in ("vb", "def")):
            v, d = S.closed(r, "vb"), S.closed(r, "def")
            if v is not None and d is not None: D.setdefault(r["problem"], {})[s] = v - d
L = [p for p in ALL if p in O and p in H and sol(H[p]) and t(O[p]) > t(H[p])]
print("240 問", len(ALL), "両方の結果あり", sum(p in O and p in H for p in ALL), "HiGHS が解き当方が遅い・解けない", len(L), "うち 1.5 倍以上", sum((t(O[p]) + 10) / (t(H[p]) + 10) >= 1.5 for p in L))
F = {p: D[p] for p in ALL if len(D.get(p, {})) == 3}
up = [p for p in F if all(x > .01 for x in F[p].values())]; dn = [p for p in F if all(x < -.01 for x in F[p].values())]
print("変数上下限の数えあり", len(N), "増える", sum(bool(x) for x in N.values()), "3 種とも比べられる", len(F), "3 種とも +1pt", len(up), "3 種とも −1pt", len(dn))
for n, X in (("+1pt", up), ("−1pt", dn)):
    print(n)
    for p in X: print(f"  {p:28s} {mean(F[p].values())*100:+.1f}pt 当方 {t(O[p]) if p in O else 0:.0f}{'' if p in O and sol(O[p]) else '*'} HiGHS {t(H[p]) if p in H else 0:.0f}{'' if p in H and sol(H[p]) else '*'} {'負け' if p in L else ''}")
