"""losers/swath3 (HEAD5 12-25 21:53 の (2)): analysis/pairrow_20261225/run_ab.py の写し (リポジトリの根の段だけ直した)。ecn23/README.md の版 (4035ff2f7f + pairdiag + samec、作業木 /home/user/es_ecn) で swath3 1T を in・ecn・off の 3 腕、種 1〜4、600 秒。
以下は元の説明: tickscan: P58 の腕の比べ (analysis/dynparam_20261223/run_dc.py の写し) (analysis/treeinc_20261222/run_p58.py の写し)。python3 run_dc.py jobs.json res.jsonl [作業木]
jobs.json は [[問題, ソルバー (ours|highs), 種, 秒, 札, {追加の環境変数}], ...]。続きから回る (札・問題・種・ソルバーで重複を見る)。
- 当方: 作業木 (既定 ../../../es_rb) の python/ を PYTHONPATH で読み、ENOMOTO_MIP_LOG=1・ENOMOTO_T_MIP_SEED=種。stderr 全体を
  logs/<札>_<問題>_s<種>_ours.log.gz に残す。
- HiGHS: highspy 1.16.1、ENOMOTO_BENCH_HIGHS_LOG=1、random_seed=種 (ENOMOTO_BENCH_HIGHS_OPT に足す)。ログ全体を残す。
- 1T、OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]  # analysis/losers_20261225/swath3 の 3 段上がリポジトリの根
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2])
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat noinc {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"; env0["PYTHONPATH"] = str(WT / "python")
for p, solver, seed, tl, tag, extra in JOBS:
    if (tag, Path(p).stem if p.endswith(".mps") else p, seed, solver) in done: continue
    mps = Path(p) if p.endswith(".mps") else rb.fetch(p, MAIN / ".miplib_cache")
    if p.endswith(".mps"): p = Path(p).stem
    env = dict(env0)
    if solver == "ours":
        env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    else:
        env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        env["ENOMOTO_BENCH_HIGHS_OPT"] = ",".join(filter(None, [f"random_seed={seed}", extra.pop("HIGHS_OPT", "")]))
    # 追加の環境変数の THREADS (2026-12-23、GZRx が足した): スレッド数 (既定 1)。ENOMOTO_MIP_THREADS にも入れる。ログの名前に _t<数> を付ける
    extra = dict(extra); th = str(extra.pop("THREADS", 1)); env["ENOMOTO_MIP_THREADS"] = th
    env.update(extra)
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(tl), "--threads", th],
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
    dc = next((json.loads(l[9:]) for l in errs.splitlines() if l.startswith("DYNCOUNT {")), None)
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}{'' if th == '1' else '_t' + th}_{solver}.log.gz", "wt") as f: f.write(out + "\n" + errs)
    with open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "solver": solver, "seed": seed, "tl": tl, "env": extra, "threads": int(th), "src": SRC, "result": res, "dyncount": dc, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(tag, p, seed, solver, res.get("status"), res.get("time"), res.get("bound"), flush=True)
