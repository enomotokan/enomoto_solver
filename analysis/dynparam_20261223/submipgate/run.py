"""試作 K (サブ MIP にするかの門、submipgate.md) の計測: python3 run.py [問題,...] → res.jsonl (続きから)。
腕は既定 (def)・門を半分 (half)・門を 2 倍 (dbl)・試作 ENOMOTO_MIP_SUBGATE=1 (sg)。問題ごと・種ごと・スレッド数ごとに 4 腕を同じ台で続けて回す。
300 秒、種 1・2、1T と 4T。OPENBLAS_NUM_THREADS=1。drop_caches はしない。ログは logs/<問題>_<腕>_t<スレッド>_s<種>.log.gz (ENOMOTO_MIP_LOG=1)。
計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = (sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else
         ["dcmulti", "exp-1-500-5-5", "neos17", "binkar10_1", "10teams", "h80x6320d", "neos-860300", "swath1", "neos5", "neos-911970"])
OUT = D / os.environ.get("SG_RES", "res.jsonl"); TL = 300
ARMS = {
    "def": {},
    # 門の値を半分・2 倍 (S4_RINSRATE 0.5・RRC_MIN_RATE 0.3・LPFACE_RATE 0.3)。値は確かめのためだけのもの
    "half": {"ENOMOTO_MIP_S4_RINSRATE": "0.25", "ENOMOTO_T_MIP_RRC_MIN_RATE": "0.15", "ENOMOTO_T_MIP_LPFACE_RATE": "0.15"},
    "dbl": {"ENOMOTO_MIP_S4_RINSRATE": "1.0", "ENOMOTO_T_MIP_RRC_MIN_RATE": "0.6", "ENOMOTO_T_MIP_LPFACE_RATE": "0.6"},
    "sg": {"ENOMOTO_MIP_SUBGATE": "1"},
}
# SG_SEEDS=1 で種 1 だけ (HEAD5 の依頼 2026-12-23: 種 1 を 1T・4T とも終えてから、門の半分・2 倍で差がなければ種 2 は回さない)
SEEDS = [int(x) for x in os.environ.get("SG_SEEDS", "1,2").split(",")]
JOBS = [(a, th, s) for th in (1, 4) for s in SEEDS for a in ARMS]
LOGS = D / os.environ.get("SG_LOGS", "logs"); LOGS.mkdir(parents=True, exist_ok=True)
done = {(r["problem"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat dynparam 試作 K (submipgate) の計測\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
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
