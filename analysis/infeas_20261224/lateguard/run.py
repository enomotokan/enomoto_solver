"""P58 を 1 問ずつ解き、後から足した前処理の期限の見張りの働いた回数 (MIP: LATEGUARD の行) と OVERRUN の行を拾う。
python3 run.py <out.jsonl> <スレッド> [秒=300]  (問題は analysis/cbcimpl_20261029/probs.py の PROBS、種 1、作業木はこのリポジトリ)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(R / "scripts")); sys.path.insert(0, str(R / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb, probs  # noqa: E401,E402
OUT = Path(sys.argv[1]); TH = sys.argv[2]; TL = sys.argv[3] if len(sys.argv) > 3 else "300"
CACHE = Path("/home/user/es_coll/.miplib_cache")
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=str(R / "python"))
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
for p in probs.PROBS:
    if p in done:
        continue
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, CACHE)), "--time-limit", TL, "--threads", TH],
                        env=env, capture_output=True, text=True, errors="replace", cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
    lg = [l for l in pr.stderr.splitlines() if "LATEGUARD" in l or "OVERRUN" in l or "past the presolve deadline or the stop signal;" in l or "LIFTSPP: stopped" in l]
    rec = {"problem": p, "threads": int(TH), "status": res.get("status"), "time": res.get("time"), "nodes": res.get("nodes"), "objective": res.get("objective"), "wall": round(time.time() - t0, 1), "lines": lg}
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(p, rec["status"], rec["time"], lg, flush=True)
