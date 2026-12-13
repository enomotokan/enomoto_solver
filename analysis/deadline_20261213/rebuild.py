"""LP の標準形の作り直しの手間を測る: python analysis/deadline_20261213/rebuild.py <出力 jsonl> <スレッド数> <秒> [問題 ...] (既定は P58)
ENOMOTO_MIP_REBUILD_DIAG=1 で解き、標準エラーの `REBUILD_DIAG` の行 (全部のスレッドの作り直しの回数・行の非零・秒) を 1 行ずつ残す。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
out, th, tl = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
ps = sys.argv[4:] or json.loads((WT / "analysis/lcggain_20261208/p58.json").read_text())
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
env = dict(os.environ, ENOMOTO_MIP_REBUILD_DIAG="1", ENOMOTO_MIP_THREADS=th, OPENBLAS_NUM_THREADS="1")
for p in ps:
    if p in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    t0 = time.time()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th], env=env, capture_output=True, text=True)
    m = re.search(r"REBUILD_DIAG rebuilds (\d+) nonzeros (\d+) secs ([0-9.]+) \(solve ([0-9.]+)s\)", pr.stderr)
    res = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.stdout.strip() else {"status": "crash"}
    rec = {"problem": p, "threads": int(th), "tl": float(tl), "wall": time.time() - t0, "status": res.get("status"), "time": res.get("time"),
           "rebuilds": int(m[1]) if m else None, "nnz": int(m[2]) if m else None, "rb_secs": float(m[3]) if m else None, "solve": float(m[4]) if m else None}
    with open(out, "a") as f: f.write(json.dumps(rec) + "\n")
    print(p, rec["status"], rec["time"] and round(rec["time"], 1), rec["rebuilds"], rec["rb_secs"], flush=True)
