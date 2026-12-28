"""mushroom-best の並べ替え q3〜q6 (選別に使っていない並び) × 種 1・2 で、既定と `rstnnz` だけ戻した形を比べる。1T、600 秒、直列。
python3 mk_mbq.py 置き場 -> jobs_mbq/<並び>_<種>.json (腕の順は交互)"""
import json, subprocess, sys
from pathlib import Path
D = Path(sys.argv[1]); H = Path(__file__).resolve().parent; M = H.parents[1]
A = [("mq_def", {}), ("mq_nz", {"ENOMOTO_MIP_NOCONST": "0,b1,b2,b3,b4,b7,b9,b6-rstnnz"})]
(H / "jobs_mbq").mkdir(exist_ok=True)
for q in (3, 4, 5, 6):
    m = D / f"mushroom-best_q{q}.mps"
    if not m.exists(): subprocess.run([sys.executable, "-I", H.parent / "frac_20261226/permute_mps.py", M / ".miplib_cache/mushroom-best.mps", m, str(q)], check=True)
    for s in (1, 2):
        json.dump([[str(m), "ours", s, 600, f"{t}_t1", {"THREADS": "1", **e}] for t, e in (A if (q + s) % 2 else A[::-1])], open(H / f"jobs_mbq/{q}_{s}.json", "w"))
