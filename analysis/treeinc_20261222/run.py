"""treeinc の計測: python3 analysis/treeinc_20261222/run.py K <台の名> → res_s<K>_<台>.jsonl (止めても同じコマンドで続きから)。
shards.json の K 番目の (問題, 種) を、今の先端 (印なしの既定) 1T と HiGHS 1.16.1 (highspy) 1T で、600 秒、同じ台で続けて回す。
- 当方: ENOMOTO_T_MIP_SEED=種、ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_TRACE_INC=1 の標準エラー全体を logs/<問題>_s<種>_ours.log.gz に残す
  (`MIP: new incumbent 値 at node N (t s) [手段]` と `MIP-INC` で、最適値を見つけた時刻・ノード・手段を読む)。
- HiGHS: random_seed=種、ログ全体を logs/<問題>_s<種>_highs.log.gz に残す (表の Src・Proc.)。
OPENBLAS_NUM_THREADS=1。drop_caches はしない。計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
K = int(sys.argv[1]); HOST = sys.argv[2]
SH = json.load(open(D / "shards.json"))["shards"][K]
OUT = D / f"res_s{K}_{HOST}.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["problem"], r["seed"], r["solver"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat treeinc 分担 {K}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass


atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for p, seed in SH:
    for solver in ("ours", "highs"):
        if (p, seed, solver) in done: continue
        for a in range(5):
            try: mps = rb.fetch(p, WT / ".miplib_cache"); break
            except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
        else:
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "seed": seed, "solver": solver, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
            continue
        env = dict(env0)
        if solver == "ours":
            env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_T_MIP_SEED=str(seed))
        else:
            env.update(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=f"random_seed={seed}")
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", "600", "--threads", "1"],
                                env=env, capture_output=True, text=True, timeout=1000)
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
        res.pop("solution", None)
        with gzip.open(LOGS / f"{p}_s{seed}_{solver}.log.gz", "wt") as f: f.write(errs if solver == "ours" else out + "\n" + errs)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "seed": seed, "solver": solver, "tl": 600, "threads": 1, "src": SRC, "host": HOST, "result": res,
                                "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, seed, solver, res.get("status"), res.get("time"), flush=True)
