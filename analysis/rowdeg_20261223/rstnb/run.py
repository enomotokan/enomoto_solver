"""試作 RSTNB (rowdeg README 5 節) の計測: SG_THREADS=1|4 python3 run.py [問題,...] → res.jsonl (続きから)。
腕は既定 (def) と試作 ENOMOTO_MIP_RSTNB=1 (nb)。問題ごと・種ごとに 2 腕を同じ台で続けて回す。
300 秒、種 1〜3。スレッド数は SG_THREADS (既定 1)。OPENBLAS_NUM_THREADS=1。drop_caches はしない。ログは logs/<問題>_<腕>_t<スレッド>_s<種>.log.gz (ENOMOTO_MIP_LOG=1)。
計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = (sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else
         ["mas74", "mas76", "blend2", "eil33-2", "drayage-25-23", "drayage-100-23", "binkar10_1", "timtab1", "mik-250-20-75-4", "10teams", "blp-ar98", "neos-911970", "swath1", "supportcase26", "mc11", "roll3000", "pg5_34"])
OUT = D / os.environ.get("SG_RES", "res.jsonl"); TL = 300
ARMS = {"def": {}, "nb": {"ENOMOTO_MIP_RSTNB": "1"}}
# SG_SEEDS で種を選ぶ (既定 1〜3)
SEEDS = [int(x) for x in os.environ.get("SG_SEEDS", "1,2,3").split(",")]
THS = [int(x) for x in os.environ.get("SG_THREADS", "1").split(",")]
JOBS = [(a, th, s) for th in THS for s in SEEDS for a in ARMS]
LOGS = D / os.environ.get("SG_LOGS", "logs"); LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat rowdeg 試作 RSTNB の計測\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for p in PROBS:
    mps = rb.fetch(p, WT / ".miplib_cache")
    for arm, th, seed in JOBS:
        if (p, arm, th, seed) in done: continue
        env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed)); env.update(ARMS[arm])
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                env=env, capture_output=True, text=True, timeout=TL + 600)
            out, errs, rc = pr.stdout, pr.stderr, pr.returncode
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); errs = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); rc = "timeout"
        res = None
        for l in reversed(out.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass  # noqa: BLE001
        if res is None: res = {"status": "crash", "rc": rc}
        with gzip.open(LOGS / f"{p}_{arm}_t{th}_s{seed}.log.gz", "wt") as f: f.write(out + "\n" + errs)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "arm": arm, "threads": th, "seed": seed, "tl": TL, "src": SRC, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, arm, th, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
