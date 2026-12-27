"""丸めが走る問題 (cnt_t1.jsonl) の作業表: python3 mkjobs_run.py 並べ替えの置き場。×1・q1・q2 (元の並び・並べ替え 2 通り、種 1) を既定と sadcbtreni で交互に。
数えの走 (4 並列、300 秒) で丸めの終わりまで 40 秒を超えた問題を重い方 (300 秒) にする"""
import json, subprocess, sys
from pathlib import Path
Q = Path(sys.argv[1]); C = Path(__file__).resolve().parents[2] / ".miplib_cache"; PM = Path(__file__).resolve().parents[1] / "frac_20261226/permute_mps.py"
R = [json.loads(l) for l in open("cnt_t1.jsonl")]; run = [r for r in R if r.get("ran")]
G = {"60": sorted(r["problem"] for r in run if r["wall"] <= 40), "300": sorted(r["problem"] for r in run if r["wall"] > 40)}
for tl, ps in G.items():
    print(tl, len(ps), ps)
    for p in ps:
        for q in "12":
            d = Q / f"{p}__q{q}.mps"
            if not d.exists(): subprocess.run([sys.executable, "-I", str(PM), str(C / f"{p}.mps"), str(d), q], check=True)
    for th in "14":
        J = []
        for i, p in enumerate(ps):
            for k, v in enumerate((p, str(Q / f"{p}__q1.mps"), str(Q / f"{p}__q2.mps"))):
                for a in (("def", "sadcbtreni") if (i + k) % 2 == 0 else ("sadcbtreni", "def")):
                    e = {} if a == "def" else {"ENOMOTO_MIP_CENTRALLS": a}
                    if th == "4": e["THREADS"] = th
                    J.append([v, "ours", 1, float(tl), f"{a}_t{th}_{tl}", e])
        json.dump(J, open(f"jobs_run{tl}_t{th}.json", "w"))
