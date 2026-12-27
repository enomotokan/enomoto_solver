"""6 問 × (元の並び・q1) × 4 本の腕 (既定・案 1 = nc・案 2 = r・両方 = ncr)、1T・600 秒・種 1。同じ (問題, 並び) の腕は同じ列で続けて、始めの腕をずらして回す。
python3 mkjobs.py 並べ替えの置き場 → jobs_a0.json〜jobs_a2.json (3 列)"""
import json, subprocess, sys
from pathlib import Path
Q = Path(sys.argv[1]); Q.mkdir(exist_ok=True); C = Path(__file__).resolve().parents[2] / ".miplib_cache"; PM = Path(__file__).resolve().parents[1] / "frac_20261226/permute_mps.py"
P = [["cmflsp50-24-8-8", "bab2"], ["neos-2746589-doon", "csched007"], ["irish-electricity", "germanrr"]]
A = ["def", "nc", "r", "ncr"]
for c, ps in enumerate(P):
    J = []
    for i, p in enumerate(ps):
        d = Q / f"{p}__q1.mps"
        if not d.exists(): subprocess.run([sys.executable, "-I", str(PM), str(C / f"{p}.mps"), str(d), "1"], check=True)
        for k, v in enumerate((p, str(d))):
            o = (c + 2 * i + k) % 4
            for a in A[o:] + A[:o]: J.append([v, "ours", 1, 600.0, f"{a}_t1", {} if a == "def" else {"ENOMOTO_MIP_NESTHS": a}])
    json.dump(J, open(Path(__file__).with_name(f"jobs_a{c}.json"), "w"))
