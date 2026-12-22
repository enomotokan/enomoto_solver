#!/usr/bin/env python3
"""再スタート前の暫定解が前処理の後の問題のどこで外れるかを見る (README の 2 節)。1T・種 s で -v のまま回し、
「MIP: RSTINC_DIAG」の行を出し、回 1 の前処理の終わりで止める。python3 diag.py <問題> <種> [ENV=値 ...] → logs/diag_<問題>_s<種>.log.gz"""
import gzip, os, subprocess, sys, time
D = os.path.dirname(os.path.abspath(__file__))
p, seed = sys.argv[1], sys.argv[2]
extra = dict(a.split("=", 1) for a in sys.argv[3:])
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_RSTINC_DIAG="1", PYTHONPATH="/home/user/enomoto_solver/python", **extra)
t0 = time.time()
pr = subprocess.Popen([sys.executable, "/home/user/enomoto_solver/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/es_coll/.miplib_cache/{p}.mps", "--time-limit", "600", "--threads", "1"], cwd="/", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
with gzip.open(os.path.join(D, "logs", f"diag_{p}_s{seed}{'_' + os.environ['DIAG_TAG'] if os.environ.get('DIAG_TAG') else ''}.log.gz"), "wt") as f:
    seen = False  # 再スタートの後の回だけ (最初の前処理の開始解の外れは見ない)
    for l in pr.stderr:
        f.write(f"[{time.time() - t0:8.2f}] {l}")
        seen = seen or l.startswith("MIP: restart 1 (") or l.startswith("MIP: RSTINC_DIAG restart problem")
        if seen and ("RSTINC" in l or "start solution from before the restart" in l):
            print(p, seed, l.strip()[:900])
        if l.startswith("MIP: SHRINK presolve end: restart 1,"):
            print(p, seed, l.strip()[:200])
            pr.kill()
            break
pr.wait()
