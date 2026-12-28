"""control の 3 問で、札なしと k の秒・600 秒の下界を比べる: python3 ctl600.py。1T と 4T、種 1、直列、同じ (問題, スレッド) は続けて。続きから回る → ctl600.jsonl"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = "/home/user/es_b"; O = D / "ctl600.jsonl"
done = {(r["p"], r["t"], r["h"]) for r in map(json.loads, open(O))} if O.exists() else set(); t0 = time.time()
for i, (p, t) in enumerate((p, t) for p in ("control30-3-2-3", "control20-5-10-5", "control30-5-10-4") for t in (4, 1)):
    for h in (("0", "k") if i % 2 == 0 else ("k", "0")):
        if (p, t, h) in done: continue
        if time.time() - t0 > 6500: print("続きあり"); sys.exit()
        env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_THREADS=str(t), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_SPPHULL=h)
        q = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", "600", "--threads", str(t)], env=env, cwd="/", capture_output=True, text=True)
        L = [l for l in q.stdout.splitlines() if l.startswith("{")]; r = json.loads(L[-1]) if L else dict(status="none", err=q.stderr[-300:])
        r = dict(p=p, t=t, h=h, **{k: r.get(k) for k in ("status", "time", "nodes", "root_lp_value", "root_bound", "bound", "objective", "err")}); open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
