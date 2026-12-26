"""reslong.jsonl: 腕ごとに 60 秒まで回した下界。時刻 (分離 + LP の秒の累計) 1・5・20・60 秒での伸びと終わり方。検算: 下界 <= 最適値 (最小化の向き、切り離された部分の値を引いたもの)。
python3 long.py"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
SHIFT = {"mzzv42z": -800.0}  # 前処理で切り離された独立な部分の値 (MIP のログの root LP と root_lp_value の差)
SOL = {t[1]: float(t[2]) for t in (l.split() for l in open(D / "../../scripts/miplib2017-v31.solu")) if len(t) > 2}
bad = nchk = 0
for f in ("res.jsonl", "reslong.jsonl"):
    for r in map(json.loads, open(D / f)):
        for d in r["diag"]:
            z = SOL[r["p"]] - SHIFT.get(r["p"], 0)
            for k in ("cur", "all", "row", "all+row"):
                for x in d["lp_" + k]["rounds"]:
                    if x[2] is not None:
                        nchk += 1
                        if x[2] > z + 1e-6 * max(1, abs(z)): bad += 1; print("★下界が最適値を越える", f, r["p"], d["at"], k, x[2], z); break
print("検算した下界", nchk, "越えたもの", bad)
for r in map(json.loads, open(D / "reslong.jsonl")):
    for d in r["diag"]:
        if d["at"] != "end" and len(r["diag"]) > 1 and r["p"] != "mzzv42z": continue
        z = SOL[r["p"]] - SHIFT.get(r["p"], 0)
        print(f"{r['p']} {d['at']} LP {d['obj']:.8g} 最適 {z:.8g} 差 {z - d['obj']:.5g}")
        for k in ("cur", "all", "row", "all+row"):
            L = d["lp_" + k]; t = 0; g = {}; n = 0; o = d["obj"]; sep = 0
            for x in L["rounds"]:
                t += x[4] + x[5]; sep += x[4]; n += x[1]
                if x[2] is not None: o = x[2]
                for T in (1, 5, 20, 60):
                    if t <= T: g[T] = o - d["obj"]
            print(f"   {k:8s}", *(f"{T}s:{g.get(T, 0):.5g}" for T in (1, 5, 20, 60)), f"終:{o - d['obj']:.5g} ({t:.1f}s、分離 {sep:.1f}s、{len(L['rounds'])} 回、{n} 本、{'打切' if L['secs'] >= 60 else 'なくなる'})")
