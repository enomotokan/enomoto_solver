"""誤答の直し 9 つの前後の P58 の秒の計測 (perm_vbtie_20261227/run_vt.py の写し)。python3 run_pr.py jobs.json res.jsonl <作業木> [並列数 (既定 1)]
jobs.json は [[問題, 種, 秒, 札, {環境変数 (THREADS でスレッド数)}], ...]。問題は .miplib_cache の名前 (並べ替えは <名前>__q<種>)。
続きから回る。標準エラーは環境変数 LOGDIR に残す。秒を比べるときは並列数 1 (表の順に直列)。計測中の印を置く。"""
import atexit, gzip, json, os, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]).resolve(); WT = Path(sys.argv[3]).resolve(); NP = int(sys.argv[4]) if len(sys.argv) > 4 else 1
LOGS = Path(os.environ["LOGDIR"]); LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat kumeu_cut {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1")
SRC = subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
LK = threading.Lock()
def go(j):
    p, seed, tl, tag, extra = j
    if (tag, p, seed) in done: return
    mps = MAIN / ".miplib_cache" / f"{p}.mps"
    extra = dict(extra); th = str(extra.pop("THREADS", 1))
    env = dict(env0, ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS=th, **extra)
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th], env=env, cwd="/", capture_output=True, text=True, timeout=tl * 3 + 300)
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]; err = r.stderr
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
    except subprocess.TimeoutExpired as e:
        res = {"status": "hang"}; err = (e.stderr or b"").decode(errors="replace")
    vb = [l for l in err.splitlines() if "VBTIE" in l or "VBCLQ e:" in l]
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}.log.gz", "wt") as f: f.write(err)
    with LK:
        open(OUT, "a").write(json.dumps({"tag": tag, "problem": p, "seed": seed, "tl": tl, "threads": int(th), "env": j[4], "src": SRC, "np": NP, "wall": round(time.time() - t0, 1), "result": res, "vb": vb}, ensure_ascii=False) + "\n")
        print(time.strftime("%H:%M:%S"), tag, p, seed, res.get("status"), res.get("nodes"), res.get("time"), flush=True)
with ThreadPoolExecutor(NP) as ex: list(ex.map(go, JOBS))
