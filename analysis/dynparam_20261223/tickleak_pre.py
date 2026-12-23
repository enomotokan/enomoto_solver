"""P58 の各問題の外側の前処理の「CPU ÷ 手間」を取る (前処理の終わりの WCDIAG の行で止める、解き方は変えない)。
python3 tickleak_pre.py <作業木> <出力 jsonl> [<問題,...>]  (問題を省くと analysis/cbcimpl_20261029/probs.py の PROBS、1T、種 1)"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path(sys.argv[1]); OUT = Path(sys.argv[2])
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import run_miplib_benchmark as rb, probs  # noqa: E401,E402
CACHE = Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else D.parents[1] / ".miplib_cache"
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_WORKCOUNT_DIAG="1", PYTHONPATH=str(WT / "python"))
RX = re.compile(r"WCDIAG presolve: cpu ([0-9.]+) ticks ([0-9.]+)")
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
for p in (sys.argv[3].split(",") if len(sys.argv) > 3 else probs.PROBS):
    if p in done: continue
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, CACHE)), "--time-limit", "300", "--threads", "1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    res = None
    for l in pr.stderr:
        m = RX.search(l)
        if m and not l.startswith("WCDIAG sub"): res = (float(m.group(1)), float(m.group(2))); pr.kill(); break
    pr.wait()
    with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cpu": res and res[0], "ticks": res and res[1]}) + "\n")
    print(p, res, flush=True)
