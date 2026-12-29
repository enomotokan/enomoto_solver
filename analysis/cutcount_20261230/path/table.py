"""python3 table.py res.jsonl... → 腕ごとの「閉じた差の割合」の表 (md)。差 = 最適値 − その点の LP。最適値は MIPLIB の solu を内側の目的に直したもの (成分 1 つで、LP より上のとき)、
なければ書き出した問題を 20 秒解いた最良の解。種 3 つの平均 (幅)。"""
import json, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
SOLU = {}
for l in open(WT / "scripts/miplib2017-v31.solu"):
    w = l.split()
    if w[0] in ("=opt=", "=best=") and len(w) > 2: SOLU[w[1]] = float(w[2])
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[r["p"], r.get("pt"), r["stem"]] = r
def one(r, multi):
    z0, A = r["z0"], r["A"]; zs = None
    if not multi and r["p"] in SOLU:
        zs = (SOLU[r["p"]] - r["off"] * r["sg"]) * r["sg"]
        zs2 = SOLU[r["p"]] * r["sg"] - r["off"]
        zs = min((z for z in (zs, zs2) if z > z0 - 1e-6 * abs(z0) and (r["mip"] is None or z <= r["mip"] + 1e-6 * max(1, abs(r["mip"])))), default=None)
    if zs is None: zs = r["mip"]
    if zs is None or zs - z0 <= 1e-9 * max(1, abs(z0)): return None
    d = zs - z0; o = {}
    for a in {k.split(".")[0] for k in A}:
        v = [A[k]["gain"] for k in A if k.split(".")[0] == a]
        if v and all(x is not None for x in v): v = [min(1.0, x / d) for x in v]; o[a] = (sum(v) / len(v), max(v) - min(v))
    return o
AR = ["100", "110", "now", "1", "1nm", "0", "101", "102", "103", "104", "106", "107", "112", "113", "116", "117", "120", "121", "122", "99", "99+H", "99+116", "99+117", "99+113", "99+OO"]
n = {}
for k in R: n[k[:2]] = n.get(k[:2], 0) + 1
if __name__ == "__main__":
    print("| 問題 | 点 | " + " | ".join(AR) + " | 違反/検査 |\n|" + "---|" * (len(AR) + 3))
    for k, r in sorted(R.items(), key=lambda t: (t[0][1] or "", t[0][0], t[0][2])):
        if "err" in r: print(f"| {k[0]} | {k[1]} | 失敗 {r['err'][:80]} |"); continue
        o = one(r, n[k[:2]] > 1)
        if o is None: continue
        print(f"| {k[0]}{'' if n[k[:2]] == 1 else ':' + k[2]} | {k[1]} | " + " | ".join(f"{o[a][0]:.3f}" + (f"±{o[a][1]/2:.3f}" if o[a][1] > 0.002 else "") if a in o else "-" for a in AR) + f" | {r['bad']}/{r['nchk']} |")
