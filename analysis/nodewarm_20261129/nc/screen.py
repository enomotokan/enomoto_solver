"""NODECAP0 のふるい分け: [SCREEN_ENV="K=V K=V"] [SCREEN_SEED=種] python screen.py 問題... → 既定 (1 スレッド・種 1) で木の最初のノードの LP まで解き、
その LP が上限で切られたか (HO4DIAG の最初の行) を出して止める。上限 900 秒。"""
import os, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
for p in sys.argv[1:]:
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=os.environ.get("SCREEN_SEED", "1"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_HO4_DIAG="1")
    env.update(dict(kv.split("=", 1) for kv in os.environ.get("SCREEN_ENV", "").split()))
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "900", "--threads", "1"],
                          cwd=WT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    found, rootlp = None, ""
    for line in pr.stderr:
        if "MIP: root LP work" in line:
            rootlp = line.strip()[:120]
        if line.startswith("HO4DIAG") and " resolve 0 " in line:
            found = line.strip()[:260]
            break
    pr.kill(); pr.wait()
    print(f"{p} [{os.environ.get('SCREEN_ENV', '')} seed {os.environ.get('SCREEN_SEED', '1')}]: {time.time()-t0:.0f}s | {rootlp} | {found}", flush=True)
