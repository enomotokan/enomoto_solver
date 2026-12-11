"""段 1.5 の比べ: 今の既定の ENOMOTO の根の下界 (カット後) を有望 22 問で取る (4 スレッド、300 秒、種 1)。結果は enroot.jsonl。"""
import json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
WT = HERE.parents[2]
PROBS = (HERE / "probs.txt").read_text().split()
out = HERE / "enroot.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
for p in PROBS:
    if p in done:
        continue
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1")
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                        "--time-limit", "300", "--threads", "4"], capture_output=True, text=True, env=env, timeout=600)
    try:
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        res = {"error": (r.stdout + r.stderr)[-300:]}
    with open(out, "a") as f:
        f.write(json.dumps({"problem": p, "build": commit, "result": res}) + "\n")
    print(p, res.get("status"), res.get("root_bound"), res.get("root_lp_value"), flush=True)
