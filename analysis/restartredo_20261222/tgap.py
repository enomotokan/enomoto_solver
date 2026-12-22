"""turia を回 1 の根の LP の後まで走らせ、行に始めからの秒を付ける (restartredo の 2.4 節)。python3 tgap.py <出力> [ENV=値 ...]"""
import os, subprocess, sys, time
extra = dict(a.split("=", 1) for a in sys.argv[2:])
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", PYTHONPATH="/home/user/enomoto_solver/python", **extra)
t0 = time.time()
pr = subprocess.Popen([sys.executable, "/home/user/enomoto_solver/scripts/run_miplib_benchmark.py", "--worker-ours", "/home/user/es_coll/.miplib_cache/neos-4413714-turia.mps", "--time-limit", "600", "--threads", "1"], cwd="/", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
with open(sys.argv[1], "w") as f:
    for l in pr.stderr:
        f.write(f"[{time.time() - t0:8.2f}] {l}"); f.flush()
        if "SHRINK root LP end: restart 1" in l: pr.kill(); break
pr.wait()
