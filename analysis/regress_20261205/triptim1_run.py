"""triptim1 の 1T の後退の切り分け (HEAD5 の依頼、2026-12-05): python analysis/regress_20261205/triptim1_run.py <腕の名前> [種...] [-- 環境変数=値 ...]
→ triptim1.jsonl に 1 行ずつ足し、ログは logs_triptim1/<腕>_s<種>.log (途中から再開できる)。1T・600 秒、同じ機械で順に。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
args = sys.argv[1:]
ex = {}
if "--" in args:
    i = args.index("--"); ex = dict(a.split("=", 1) for a in args[i + 1:]); args = args[:i]
arm, seeds = args[0], [int(s) for s in args[1:]] or [1, 2, 3]
OUT = D / "triptim1.jsonl"
done = {(r["arm"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for seed in seeds:
    if (arm, seed) in done: continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", **ex})
    with open(D / "logs_triptim1" / f"{arm}_s{seed}.log", "w") as ef:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache/triptim1.mps"), "--time-limit", "600", "--threads", "1"],
                            cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=1300)
    try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash"}  # noqa: BLE001
    res.pop("trace", None)
    with open(OUT, "a") as f: f.write(json.dumps({"arm": arm, "seed": seed, "env": ex, "result": res, "commit": commit}) + "\n")
    print(arm, seed, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
