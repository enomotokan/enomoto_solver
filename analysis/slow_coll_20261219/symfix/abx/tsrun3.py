#!/usr/bin/env python3
# 使い方: tsrun.py <作業木> <mps> <スレッド> <秒> <ログ> [KEY=VAL ...]
# 作業木の python/ を PYTHONPATH にして --worker-ours を回し、stderr の各行に開始からの経過秒を付けてログに書く。
import os, subprocess, sys, time, json
wt, mps, th, tl, logf = sys.argv[1:6]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(dict(a.split("=", 1) for a in sys.argv[6:]))
env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = os.environ.get("SEED", "1"); env["OPENBLAS_NUM_THREADS"] = "1"
env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_MIP_TRACE_INC"] = "1"
py = os.environ.get("PY", sys.executable)
if "PY" not in os.environ: env["PYTHONPATH"] = os.path.join(wt, "python")
env.pop("SEED", None); env.pop("PY", None)
t0 = time.time()
pr = subprocess.Popen([py, os.path.join(wt, "scripts/run_miplib_benchmark.py"), "--worker-ours", mps,
                       "--time-limit", tl, "--threads", th], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
with open(logf, "w") as f:
    for l in pr.stderr:
        f.write(f"[{time.time() - t0:8.2f}] {l}"); f.flush()
out = pr.stdout.read(); pr.wait()
wall = time.time() - t0
res = [l for l in out.splitlines() if l.startswith("{")]
r = json.loads(res[-1]) if res else {"status": "crash", "rc": pr.returncode}
import resource
rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
print(json.dumps({"wall": round(wall, 1), "max_rss_mb": rss, **{k: v for k, v in r.items() if k != "trace"}}))
