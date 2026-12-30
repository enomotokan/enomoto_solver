"""waihi の既定の走り (1T) で LCGBANK の呼び出しごとの予算・成果・比を残す: python3 lcgbank.py 問題 種...
解き方は変えない (`ENOMOTO_MIP_DIAG_LCGB` は表示だけ)。ログは log/lcgbank/<問題>_s<種>.txt。"""
import os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; n = sys.argv[1]; G = D / "log/lcgbank"; G.mkdir(parents=True, exist_ok=True)
for s in sys.argv[2:]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=os.environ["BT_PKG"], OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DIAG_LCGB="1")
    p = subprocess.run([sys.executable, str(D / "worker.py"), str(D.parents[1] / f".miplib_cache/{n}.mps"), "300", "-", "-"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    keep = [x[:500] for x in p.stderr.splitlines() if re.search(r"LCGB|ROOTLCG|OBJUB|SHRINK|root LP|incumbent|presolve|restart|PRELCG", x)]
    (G / f"{n}_s{s}.txt").write_text("\n".join(keep) + "\n" + p.stdout); print(n, s, len(keep), p.stdout.strip(), flush=True)
