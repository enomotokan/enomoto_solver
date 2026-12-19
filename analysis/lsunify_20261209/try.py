"""試し: python try.py 問題,... 設定,... [スレッド] [秒] [種]
設定: def (既定)・LSUNIFY の値 (m・1 など)。当方を scripts/run_miplib_benchmark.py の worker で回し、FJ_DEBUG の LSUNIFY・mix の行と結果を出す。
結果は try.jsonl に足す。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
probs, cfgs = sys.argv[1].split(","), sys.argv[2].split(",")
th = sys.argv[3] if len(sys.argv) > 3 else "4"
tl = sys.argv[4] if len(sys.argv) > 4 else "60"
seed = sys.argv[5] if len(sys.argv) > 5 else "1"
for p in probs:
    for c in cfgs:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_FJ_DEBUG="1", ENOMOTO_MIP_TRACE_INC="1")
        if c != "def":
            env["ENOMOTO_MIP_LSUNIFY"] = c
        t0 = time.time()
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", tl, "--threads", th], cwd=WT, env=env, capture_output=True, text=True)
        res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
        tr = [[float(a), float(b)] for _, a, b in (l.split() for l in r.stderr.splitlines() if l.startswith("MIP-INC "))]
        info = [l.strip()[:300] for l in r.stderr.splitlines() if "LSUNIFY" in l or "FJ/Local-MIP mix" in l]
        row = {"problem": p, "cfg": c, "threads": th, "tl": tl, "seed": seed, "result": {k: res.get(k) for k in ("status", "objective", "bound", "time", "nodes", "first_solution_time")}, "trace": tr, "info": info, "wall": round(time.time() - t0, 1)}
        with open(D / "try.jsonl", "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, c, res.get("status"), res.get("objective"), res.get("first_solution_time"), info[-1:] if info else "", flush=True)
