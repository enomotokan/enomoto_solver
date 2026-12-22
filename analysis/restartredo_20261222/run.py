"""restartredo の計測: python3 run.py <組> → res_<組>.jsonl (続きから)。組は p58 (analysis/rowsymh_20261210/p58.txt の 58 問) か
gs (gapsplit の 100 問のうち再スタートの起きた 21 問、count_gapsplit.json) か
hd (gapsplit で HiGHS だけが再スタートした 33 問。最初の根の判定 (木の始めか再スタート 1) までで止める)。
今の先端 (印なしの既定)、1T・種 1・600 秒、OPENBLAS_NUM_THREADS=1。drop_caches はしない。
ログは ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_DEBUG_PRETIME=1 の全体に、行ごとに始めからの秒を付けて logs/<組>/<問題>.log.gz に残す。
計測中の印 <git dir>/measuring を置く (build_checked・push_checked が見る)。"""
import atexit, gzip, json, os, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
SET = sys.argv[1]
if SET == "p58":
    PROBS = [l.split()[0] for l in open(WT / "analysis/rowsymh_20261210/p58.txt") if l.strip() and not l.startswith("#")]
elif SET == "gs":
    PROBS = [o["problem"] for o in json.load(open(D / "count_gapsplit.json")) if o["shrink_max"] > 0]
elif SET == "hd":
    PROBS = [o["problem"] for o in json.load(open(D / "count_gapsplit.json")) if o["highs"] > 0 and o["shrink_max"] == 0]
else:
    sys.exit("組は p58・gs・hd")
STOP = ("TRSTAT: tree start", "MIP: restart 1 (") if SET == "hd" else ()
OUT = D / f"res_{SET}.jsonl"; LOGS = D / "logs" / SET; LOGS.mkdir(parents=True, exist_ok=True)
done = {r["problem"] for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat restartredo {SET}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="1", ENOMOTO_MIP_TRACE_INC="1", PYTHONPATH=str(WT / "python"))
for p in PROBS:
    if p in done: continue
    mps = rb.fetch(p, Path("/home/user/es_coll/.miplib_cache") if Path("/home/user/es_coll/.miplib_cache").is_dir() else WT / ".miplib_cache")
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                          cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    with gzip.open(LOGS / f"{p}.log.gz", "wt") as f:
        for l in pr.stderr:
            f.write(f"[{time.time() - t0:8.2f}] {l}")
            if STOP and any(k in l for k in STOP):
                f.write(f"[{time.time() - t0:8.2f}] RUNPY: stopped at the first root decision\n"); pr.kill(); break
    out = pr.stdout.read(); pr.wait()
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    if res is None: res = {"status": "stopped" if STOP and pr.returncode and pr.returncode < 0 else "crash", "rc": pr.returncode}
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "set": SET, "seed": 1, "tl": 600, "threads": 1, "src": SRC, "cpu": CPU, "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, res.get("status"), res.get("time"), flush=True)
print("all-done")
