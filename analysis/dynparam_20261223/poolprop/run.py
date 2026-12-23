"""試作 E (カットプールの伝播の止め方、HEAD5 の依頼 2026-12-23) の計測: python3 run.py 問題,... スレッド,... → res.jsonl (続きから)。
腕: def (既定)、r05・r2 (ENOMOTO_T_MIP_CUTPOOL_PROP_MIN_RATE を半分・2 倍)、t05・t2 (ENOMOTO_T_MIP_CUTPOOL_PROP_TRIAL を半分・2 倍)、
be (ENOMOTO_MIP_CUTPOOL_PROP_BE=b、手間の損益分岐)、off (伝播を切る、PP_ARMS=off で選んだときだけ)。
種は PP_SEEDS (既定 1)、300 秒。ENOMOTO_MIP_DET1T は付けない (既定 onilkWPFG のまま、FVQq の訂正 ad398c97f3)。OPENBLAS_NUM_THREADS=1。drop_caches はしない。
ログ (標準エラー全体、ENOMOTO_MIP_LOG=1・CUTPOOL_PROP_BE に d を足す) は logs/<問題>_<腕>_t<スレッド>_s<種>.log.gz。
計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROBS = sys.argv[1].split(","); THS = [int(x) for x in sys.argv[2].split(",")]
OUT = D / os.environ.get("PP_RES", "res.jsonl"); TL = int(os.environ.get("PP_TL", "300"))
ARMS = {"def": {}, "r05": {"ENOMOTO_T_MIP_CUTPOOL_PROP_MIN_RATE": "0.005"}, "r2": {"ENOMOTO_T_MIP_CUTPOOL_PROP_MIN_RATE": "0.02"},
        "t05": {"ENOMOTO_T_MIP_CUTPOOL_PROP_TRIAL": "500"}, "t2": {"ENOMOTO_T_MIP_CUTPOOL_PROP_TRIAL": "2000"},
        "be": {"ENOMOTO_MIP_CUTPOOL_PROP_BE": "bd"}, "off": {"ENOMOTO_MIP_NO_CUTPOOL_PROP": "1"}}
# be0・be05・be2: 締め 1 本の換算 (ENOMOTO_T_MIP_CUTPOOL_PROP_BE_TW、既定 1) を 0・0.5・2 にしたもの (決め打ちの換算の感度、FVQq の依頼)
ARMS.update({f"be{n}": {"ENOMOTO_MIP_CUTPOOL_PROP_BE": "bd", "ENOMOTO_T_MIP_CUTPOOL_PROP_BE_TW": v} for n, v in (("0", "0"), ("05", "0.5"), ("2", "2"))})
SEL = os.environ.get("PP_ARMS", "def,r05,r2,t05,t2,be").split(",")
SEEDS = [int(x) for x in os.environ.get("PP_SEEDS", "1").split(",")]
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["problem"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat poolprop 計測\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for th in THS:
    for p in PROBS:
        mps = rb.fetch(p, WT / ".miplib_cache")
        for seed in SEEDS:
            for arm in SEL:
                if (p, arm, th, seed) in done: continue
                env = dict(env0); env.update(ARMS[arm])
                env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed); env["ENOMOTO_MIP_THREADS"] = str(th)
                env["ENOMOTO_MIP_CUTPOOL_PROP_BE"] = env.get("ENOMOTO_MIP_CUTPOOL_PROP_BE", "") + "d"
                t0 = time.time()
                try:
                    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                        env=env, capture_output=True, text=True, timeout=TL + 600)
                    out, errs = pr.stdout, pr.stderr
                except subprocess.TimeoutExpired as e:
                    out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); errs = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
                res = None
                for l in reversed(out.strip().splitlines()):
                    if l.startswith("{"):
                        try: res = json.loads(l); break
                        except Exception: pass  # noqa: BLE001
                if res is None: res = {"status": "crash"}
                stops = [l for l in errs.splitlines() if "cut pool propagation stopped" in l]
                with gzip.open(LOGS / f"{p}_{arm}_t{th}_s{seed}.log.gz", "wt") as f: f.write(out + "\n" + errs)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": p, "arm": arm, "threads": th, "seed": seed, "tl": TL, "src": SRC, "result": res, "stops": len(stops), "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(p, arm, th, seed, res.get("status"), res.get("objective"), res.get("time"), "stops", len(stops), flush=True)
