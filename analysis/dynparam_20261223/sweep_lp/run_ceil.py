"""候補の天井の計測 (直列)。python3 run_ceil.py jobs.json res.jsonl
jobs.json は [[問題, 種, 時間の上限, 札, 回, {環境変数}], ...] で、書いた順に回す (腕を交互に並べておく)。続きから回る (札・問題・種・回)。
どの腕も ENOMOTO_MIP_DYNCOUNT=lp (LP の領域だけの数え。LP の主ループの秒 lp_us・反復を取るため。手間は腕で同じ)。子のプロセスの CPU 秒も残す。1T、drop_caches なし。
計測中の印 <git dir>/measuring を置く。"""
import atexit, json, os, resource, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
key = lambda r: (r["tag"], r["problem"], r["seed"], r["rep"])
done = {key(r) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
git = lambda *a: subprocess.run(["git", "-C", str(WT), *a], capture_output=True, text=True).stdout.strip()
SRC = git("rev-parse", "--short=10", "HEAD"); MARK = Path(git("rev-parse", "--absolute-git-dir")) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat ceil {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True) if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") else None)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DYNCOUNT="lp")
cpu = lambda: (lambda u: u.ru_utime + u.ru_stime)(resource.getrusage(resource.RUSAGE_CHILDREN))
for p, seed, tl, tag, rep, extra in JOBS:
    if (tag, p, seed, rep) in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {**env0, "ENOMOTO_T_MIP_SEED": str(seed), **extra}
    c0, t0 = cpu(), time.time()
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                        env=env, capture_output=True, text=True, timeout=tl * 1.5 + 120, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    dc = next((json.loads(l[9:]) for l in pr.stderr.splitlines() if l.startswith("DYNCOUNT {")), None)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "seed": seed, "rep": rep, "tl": tl, "env": extra, "src": SRC, "result": res, "dyncount": dc, "cpu": round(cpu() - c0, 3), "wall": round(time.time() - t0, 3), "load": os.getloadavg()[0], "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, rep, res.get("status"), res.get("nodes"), res.get("time"), dc and round(dc["lp_us"] / 1e6, 2), flush=True)
