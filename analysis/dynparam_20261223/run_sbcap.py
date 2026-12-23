"""試作 H (a) `ENOMOTO_MIP_SBCAPLB` の比べ (sbiter.md の 4 節)。run_dc.py の写しで、スレッド数を腕ごとに持てるようにしたもの。
python3 run_sbcap.py jobs.json res.jsonl [作業木]
jobs.json は [[問題, 種, 秒, スレッド数, 札, {追加の環境変数}], ...]。続きから回る (札・問題・種・スレッド数で重複を見る)。
- 作業木 (既定はこのリポジトリ) の python/ を PYTHONPATH で読み、ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種・ENOMOTO_MIP_THREADS=スレッド数。
  ENOMOTO_MIP_DET1T は付けない (既定の onilkWPFG のまま、README 4 節の訂正 ad398c97f3)。
- stderr 全体を logs/<札>_<問題>_s<種>_t<スレッド数>.log.gz に残す (logs/ はコミットしない)。
- OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat sbcap {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"; env0["PYTHONPATH"] = str(WT / "python")
for p, seed, tl, th, tag, extra in JOBS:
    if (tag, p, seed, th) in done: continue
    mps = rb.fetch(p, MAIN / ".miplib_cache")
    env = dict(env0)
    env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed); env["ENOMOTO_MIP_THREADS"] = str(th)
    env.update(extra)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                            env=env, capture_output=True, text=True, timeout=tl * 1.5 + 120, cwd="/")
        out, errs, rc = pr.stdout, pr.stderr, pr.returncode
    except subprocess.TimeoutExpired as e:
        dec = lambda b: b.decode() if isinstance(b, bytes) else (b or "")
        out, errs, rc = dec(e.stdout), dec(e.stderr), "timeout"
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "crash", "rc": rc}
    cap = next((l for l in errs.splitlines() if l.startswith("MIP: SBCAPLB:")), None)
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}_t{th}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "seed": seed, "threads": th, "tl": tl, "env": extra, "src": SRC, "result": res, "sbcaplb": cap,
                            "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, th, res.get("status"), res.get("time"), res.get("nodes"), flush=True)
