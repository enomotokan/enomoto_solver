"""既定の候補の重ね (combo) の P58 1T (HEAD5 の依頼 2026-12-22、Gw2y)。analysis/rowkeep_20261222/run_t4.py の写しで、作業の {追加の環境変数} に
"WT": <作業木> があれば、その作業を指定の作業木の build で解く (腕ごとに版が違うため)。: RB_THREADS=1 python3 run.py jobs.json res.jsonl [既定の作業木]
jobs.json は [[問題, ソルバー (ours|highs), 種, 秒, 札, {追加の環境変数}], ...]。続きから回る (札・問題・種・ソルバーで重複を見る)。
- 当方: 作業木 (既定 ../../../es_gp) の python/ を PYTHONPATH で読み、ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種。stderr 全体を
  logs/<札>_<問題>_s<種>_ours.log.gz に残す。
- HiGHS: highspy 1.16.1、ENOMOTO_BENCH_HIGHS_LOG=1、random_seed=種 (ENOMOTO_BENCH_HIGHS_OPT に足す)。ログ全体を残す。
- --threads と ENOMOTO_MIP_THREADS を RB_THREADS (既定 4) にする。OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN.parent / "es_gp"
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def _src(w): return subprocess.run(["git", "-C", str(w), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip() + ("+dirty" if subprocess.run(["git", "-C", str(w), "diff", "--quiet", "--", "src"]).returncode else "")
SRC = _src(WT)
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat combo {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
TH = os.environ.get("RB_THREADS", "4")
env0["OPENBLAS_NUM_THREADS"] = "1"; 
for p, solver, seed, tl, tag, extra in JOBS:
    extra = dict(extra); jwt = Path(extra.pop("WT")) if "WT" in extra else WT; jsrc = _src(jwt) if jwt != WT else SRC
    if (tag, Path(p).stem if p.endswith(".mps") else p, seed, solver) in done: continue
    mps = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache")
    if p.endswith(".mps"): p = Path(p).stem
    env = dict(env0); env["PYTHONPATH"] = str(jwt / "python")
    if solver == "ours":
        env["ENOMOTO_MIP_THREADS"] = TH; env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    else:
        env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        env["ENOMOTO_BENCH_HIGHS_OPT"] = ",".join(filter(None, [f"random_seed={seed}", extra.pop("HIGHS_OPT", "")]))
    env.update(extra)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(jwt / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(tl), "--threads", TH],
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
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}_{solver}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "solver": solver, "seed": seed, "tl": tl, "env": extra, "src": jsrc, "result": res, "wall": round(time.time() - t0, 1), "load": [round(x, 2) for x in os.getloadavg()], "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, solver, res.get("status"), res.get("time"), res.get("bound"), flush=True)
