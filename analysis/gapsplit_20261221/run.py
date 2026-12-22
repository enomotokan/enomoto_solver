"""gapsplit の計測: python3 run.py K → res_sK.jsonl (続きから)。shards.json の K 番目の問題を、今の先端 (印なしの既定) 1T と
HiGHS 1.16.1 (highspy) 1T で、種 1・600 秒、同じ台で続けて回す。OPENBLAS_NUM_THREADS=1。drop_caches はしない。
当方は ENOMOTO_MIP_LOG=1 のログから要る行だけ logs/<問題>_ours.log.gz に、HiGHS はログ全体を logs/<問題>_highs.log.gz に残す。
計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
K = int(sys.argv[1]); SH = json.load(open(D / "shards.json"))[K]; OUT = D / f"res_s{K}.jsonl"
# run.py K S: 分担 K の S 番目から後ろを別の台で引き取る → res_sK_fromS.jsonl
if len(sys.argv) > 2: S0 = int(sys.argv[2]); SH = SH[S0:]; OUT = D / f"res_s{K}_from{S0}.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["problem"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
SRC = os.environ.get("GAPSPLIT_SRC") or subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat gapsplit 分担 {K}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
HOST = os.environ.get("GAPSPLIT_HOST", "?")
# 当方のログで残す行
KEEP = re.compile(r"^(TRSTAT|MIP: +[0-9.]+s nodes|MIP: node diag|MIP: branching:|MIP: SHRINK|MIP: root LP|MIP: solve returned|MIP: restart|MIP: tree|MIP: pseudocost|MIP: reliab|MIP: GAP1|MIP: dual proofs|MIP: adaptive node cuts|MIP: basis nb diag|MIP: presolve: rows|Presolve:|MIP: objective step|MIP: dive|MIP: node select|MIP: plunge|MIP: cut|MIP: CUT|CUTMIX|MIP: separation|MIP: root cut|MIP: root bound|MIP: ROOTLPP|MIP: finish|MIP: time|TIME)")
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
for p in SH:
    for solver in ("ours", "highs"):
        if (p, solver) in done: continue
        for a in range(5):
            try: mps = rb.fetch(p, WT / ".miplib_cache"); break
            except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
        else:
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "solver": solver, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
            continue
        env = dict(env0)
        if solver == "ours": env["ENOMOTO_MIP_LOG"] = "1"
        else: env["ENOMOTO_BENCH_HIGHS_LOG"] = "1"
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", "600", "--threads", "1"],
                                env=env, capture_output=True, text=True, timeout=1000)
            out, errs, rc = pr.stdout, pr.stderr, pr.returncode
        except subprocess.TimeoutExpired as e:
            out, errs, rc = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""), "timeout"
        res = None
        for l in reversed(out.strip().splitlines()):
            if l.startswith("{"):
                try: res = json.loads(l); break
                except Exception: pass
        if res is None: res = {"status": "crash", "rc": rc}
        # trace (暫定解の履歴 [時刻, 値]) は残す (解探しの分類に使う)
        if solver == "ours":
            log = "\n".join(l for l in errs.splitlines() if KEEP.match(l))
        else:
            log = out + "\n" + errs
        with gzip.open(LOGS / f"{p}_{solver}.log.gz", "wt") as f: f.write(log)
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "solver": solver, "seed": 1, "tl": 600, "threads": 1, "src": SRC, "host": HOST, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, solver, res.get("status"), res.get("time"), flush=True)
