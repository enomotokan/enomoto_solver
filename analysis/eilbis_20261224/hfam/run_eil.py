# 先端 ../es_tip7 (d9a35ed7f6) で eil33-2 の種 1〜5 を CUTSEL_HFAM=1・=r で 600 秒・1T 解く (HEAD5 の依頼、続きから)
import json, os, re, subprocess, sys, gzip
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; W = ROOT.parent / "es_tip7"
OUT = D / "res_eil.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["arm"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
for s in range(1, 6):
    for arm in (["1", "r"] if s % 2 else ["r", "1"]):
        if (arm, s) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_CUTSEL_HFAM=arm)
        pr = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(ROOT / ".miplib_cache/eil33-2.mps"), "--time-limit", "600", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/", timeout=1000)
        log = pr.stderr
        with gzip.open(LOGS / f"eil33-2_hfam{arm}_s{s}.log.gz", "wt") as f: f.write(log)
        res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        m = re.search(r"cut selection probe \(\d+ rounds\): (.*)", log)
        row = {"arm": arm, "seed": s, "status": res["status"], "time": res["time"], "nodes": res["nodes"], "root_bound": res["root_bound"],
               "cutloop": (lambda m: float(m.group(1)) if m else None)(re.search(r"cut loop done: .*obj [0-9.e+-]+ -> ([0-9.e+-]+)", log)), "probe": m.group(1) if m else None}
        print(json.dumps(row), flush=True)
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
