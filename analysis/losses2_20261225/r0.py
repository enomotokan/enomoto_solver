# 二分用: bohle 1T 種 1・600 秒の上限で回し、根の LP の反復とカット 0 巡目の行が出たら止めて表示する
# 使い方: python3 r0.py <worktree> [ENV=VAL ...]
import os, subprocess, sys, time
from pathlib import Path
WT = Path(sys.argv[1]); MAIN = Path(__file__).resolve().parents[2]
mps = next(MAIN.glob(".miplib_cache/neos-3402454-bohle.mps*"))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
for a in sys.argv[2:]:
    k, v = a.split("=", 1); env[k] = v
pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                      env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
t0 = time.time()
for l in pr.stderr:
    if l.startswith("MIP: root LP 0") or "learned" in l and "ROOTLCG l" in l or l.startswith("MIP: cut round 0:") and " cuts (of " in l:
        print(f"{time.time()-t0:6.1f} {l.rstrip()[:200]}", flush=True)
    if l.startswith("MIP: cut round 1:") and " cuts (of " in l:
        break
pr.kill(); pr.wait()
