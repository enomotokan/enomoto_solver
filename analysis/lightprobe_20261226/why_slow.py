"""30n20b8 を IMPLKEEP なし・k・kp でログつきに解き、ログを残す (1T、逐次)。CUT があれば打ち切り値 (最適値) を最初から与える。python3 why_slow.py 作業木 ログの置き場所"""
import os, subprocess, sys, time
sys.path.insert(0, "/home/user/enomoto_solver/scripts"); import run_miplib_benchmark as rb
from pathlib import Path
WT, O = sys.argv[1:3]; os.makedirs(O, exist_ok=True); f = str(rb.fetch("30n20b8", Path("/home/user/enomoto_solver/.miplib_cache")))
for s in os.environ.get("SEEDS", "1 2 3").split():
    for a in os.environ.get("ARMS", "0 k kp").split():
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") or k == "ENOMOTO_MIP_LCGBANK"}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_IMPLKEEP=a, **({"ENOMOTO_MIP_CUTOFF": os.environ["CUT"]} if "CUT" in os.environ else {})); t = time.time()
        r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "300", "--threads", "1"], env=env, cwd=WT, capture_output=True, text=True); open(f"{O}/{a}_{s}.log", "w").write(r.stderr + r.stdout); print(a, s, round(time.time() - t, 1), r.stdout.strip()[-330:], flush=True)
