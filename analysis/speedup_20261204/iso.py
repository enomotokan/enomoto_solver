"""8 節: P の 4T で少し遅れた問題を、部品ごとに =0 にして回し直す (4T・種 1〜3・60 秒、同じ機械で続けて):
python analysis/speedup_20261204/iso.py → iso.jsonl (途中から再開できる)。腕: def (今の既定、FEAS_EARLY_SPLIT は既定で外れている)、
waitcut0・probeseq0・cutsel0 (それぞれ 1 つだけ =0)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
PS = ["rout", "mc11", "neos-860300", "physiciansched6-2", "eil33-2"]
ARMS = {"def": {}, "waitcut0": {"ENOMOTO_MIP_BG_DETERM_WAITCUT": "0"}, "probeseq0": {"ENOMOTO_MIP_PROBE_SEQ": "0"}, "cutsel0": {"ENOMOTO_MIP_CUTSEL_PROBE_WORK": "0"}}
OUT = D / "iso.jsonl"
done = {(r["problem"], r["seed"], r["cfg"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
for seed in (1, 2, 3):
    for p in PS:
        for cfg, ex in ARMS.items():
            if (p, seed, cfg) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": "4", "ENOMOTO_T_MIP_SEED": str(seed), **ex})
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "4"],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=700)
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            res.pop("trace", None)
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "seed": seed, "cfg": cfg, "result": res, "commit": commit}) + "\n")
            print(p, seed, cfg, res.get("status"), res.get("time"), flush=True)
print("ISO_DONE")
