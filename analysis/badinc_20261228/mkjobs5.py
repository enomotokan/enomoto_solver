"""gt の 2 度目の確かめの作業表 (1T・600 秒、腕 def・gt)。5 問 × (×1 の種 4・5、並べ替え q1 の種 1)。同じ組の腕は続けて、順は組ごとに入れ替える"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; C = MAIN / ".miplib_cache"
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
C3 = [[], [], []]; n = 0
for q, s in (("x1", 4), ("x1", 5), ("q1", 1)):
    for p in ("brazil3", "nexp-150-20-8-5", "academictimetablesmall", "neos-3216931-puriri", "satellites2-40"):
        path = p
        if q != "x1":
            dst = C / "perm" / f"{p}_{q}.mps"; path = str(dst)
            if not dst.exists(): subprocess.run([sys.executable, "-I", str(MAIN / "analysis/frac_20261226/permute_mps.py"), str(rb.fetch(p, C)), str(dst), q[1]], check=True)
        k = (n + n // 3) % 2
        for a in ["def", "gt"][k:] + ["def", "gt"][:k]:
            C3[n % 3].append([path, "ours", s, 600.0, f"{a}5_t1_{q}", {"ENOMOTO_MIP_DEBUG_RHSTAT": "1", **({} if a == "def" else {"ENOMOTO_MIP_BADINC": a})}])
        n += 1
for i, c in enumerate(C3): json.dump(c, open(D / f"jobs_e{i}.json", "w")); print(len(c), sum(j[4].startswith("def") for j in c[::2]))
