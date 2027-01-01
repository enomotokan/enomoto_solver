"""A の当方の側: python3 def4.py [秒=200] [問題 ...]。既定・4T・種 1・相対ギャップ 1e-4・直列 (ほかに何も回さない)。全部の行に「@秒 」を付けて logs/def4_<問題>.log.gz に。結果は def4.jsonl。続きから回る。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from common import *
TL = float(sys.argv[1]) if len(sys.argv) > 1 else 200.0; P = sys.argv[2:] or B + C; OUT = D / "def4.jsonl"; (D / "logs").mkdir(exist_ok=True)
M = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat roottreegap def4\n"); atexit.register(lambda: M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n") and M.unlink()); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "4", "ENOMOTO_MIP_TCTRACE": "1"}
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
for p in P:
    if p in done: continue
    t0 = time.time(); pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "4"], env=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/"); res = None
    with gzip.open(D / f"logs/def4_{p}.log.gz", "wt") as f:
        for l in pr.stdout:
            if l.startswith("{"): res = json.loads(l)
            if l.startswith(("MIP:", "TCTRACE", "TRSTAT", "{")): f.write(f"@{time.time() - t0:.2f} {l}")
    pr.wait(); r = dict(problem=p, tl=TL, commit=(WT / "commit").read_text().strip()[:10], rc=pr.returncode, result=res)
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(short(p), {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")} if res else pr.returncode, flush=True)
