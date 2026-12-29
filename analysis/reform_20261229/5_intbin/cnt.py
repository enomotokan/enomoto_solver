"""一般の整数列の幅の数え: python cnt.py MPS の置き場 → 1 問 1 行の JSON (cnt_<出力名>.jsonl)。python cnt.py 置き場 出力名 並列数"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D + "/../../bound18_20261229")
def one(f):
    import numpy as np; from mlib import arrays, load
    from rw import get; a = get(f); w = np.round(a["ub"]) - np.round(a["lb"]); g = (a["integ"] > 0) & np.isfinite(a["lb"]) & np.isfinite(a["ub"]) & (w >= 2); nz = np.diff(a["st"])
    r = dict(p=os.path.basename(f)[:-4], n=a["n"], m=a["m"], nnz=int(nz.sum()), int=int((a["integ"] > 0).sum()), inf=int(((a["integ"] > 0) & ~(np.isfinite(a["lb"]) & np.isfinite(a["ub"]))).sum()), gen=int(g.sum()))
    for W in (3, 7, 15, 31, 63, 127): r[f"w{W}"] = int((g & (w <= W)).sum())
    if g.any(): r["med"] = float(np.median(w[g])); r["addnz"] = float((nz[g] * w[g]).sum())
    return r
if __name__ == "__main__":
    src, out, par = sys.argv[1], f"{D}/cnt_{sys.argv[2]}.jsonl", int(sys.argv[3])
    F = [src + "/" + p + ".mps" for p in open(D + "/../1_flowsplit/names.txt").read().split()]; F = sorted((f for f in F if os.path.exists(f)), key=os.path.getsize, reverse=True)
    with ProcessPoolExecutor(par) as ex, open(out, "w") as o:
        for r in ex.map(one, F): o.write(json.dumps(r) + "\n"); o.flush()
    R = [json.loads(l) for l in open(out)]; print(len(R), "問、幅 2 以上の有限の整数列がある", sum(r["gen"] > 0 for r in R))
    for r in sorted(R, key=lambda r: r["p"]):
        if r["gen"]: print(r["p"], *(f"{k}={r[k]:g}" for k in ("n", "m", "nnz", "gen", "inf", "w3", "w7", "w15", "w31", "w127", "med", "addnz")))
