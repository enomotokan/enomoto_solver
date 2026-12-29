"""removable.md 6 節の値の数えと、外した形の道筋の比べ (removable.md の順 14、2026-12-24)。
python3 run_s6.py jobs.json res.jsonl <作業木> [並列数 (既定 4)]
jobs.json は [[問題, 種, 秒, 札, {環境変数 (THREADS でスレッド数)}], ...]。続きから回る (札・問題・種で重複を見る)。
結果に終わりの DYN* の行 (数え) を入れ、標準エラーの全体を logs/<札>_<問題>_s<種>.log.gz に残す (コミットしない)。秒を比べるときは並列数を 1 にする。
DYN* の数えは S6_DC=1 を付けたときだけ (影の計算で遅くなるので、秒の比べでは付けない。dynparam の README 4.0 節)。2026-12-24 19:15 UTC までの結果は全部 DYNCOUNT=1 の形。"""
import atexit, gzip, json, os, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
JOBS = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); WT = Path(sys.argv[3]); NP = int(sys.argv[4]) if len(sys.argv) > 4 else 4
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat removeC {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1")
if os.environ.get("S6_DC") == "1": env0["ENOMOTO_MIP_DYNCOUNT"] = "1"
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
LK = threading.Lock()
# 子を 1 段はさんで、その子の最大の実メモリ (kB) を標準エラーの終わりに書く
RSS = "import subprocess,sys,resource;r=subprocess.run(sys.argv[1:]).returncode;print('MAXRSS_KB',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,file=sys.stderr);sys.exit(r if r>=0 else 128-r)"
def go(j):
    p, seed, tl, tag, extra = j
    if (tag, p, seed) in done: return
    with LK: mps = rb.fetch(p, MAIN / ".miplib_cache")
    extra = dict(extra); th = str(extra.pop("THREADS", 1)); nap = float(extra.pop("SLEEP", 0))  # SLEEP: 走る前に休む秒 (順番の偏りの A/A)
    env = dict(env0, ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS=th, **extra)
    if nap: time.sleep(nap)
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, "-c", RSS, sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", th], env=env, cwd="/", capture_output=True, text=True, timeout=tl * 3 + 300)
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]; err = r.stderr
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": r.returncode}
    except subprocess.TimeoutExpired as e:
        res = {"status": "hang"}; err = (e.stderr or b"").decode(errors="replace")
    rss = [int(l.split()[1]) for l in err.splitlines() if l.startswith("MAXRSS_KB ")]
    dyn = {l.split(" ", 1)[0]: l.split(" ", 1)[1] for l in err.splitlines() if l.startswith("DYN")}
    with gzip.open(LOGS / f"{tag}_{p}_s{seed}.log.gz", "wt") as f: f.write(err)
    with LK:
        open(OUT, "a").write(json.dumps({"tag": tag, "problem": p, "seed": seed, "tl": tl, "threads": int(th), "env": j[4], "src": SRC, "dc": "ENOMOTO_MIP_DYNCOUNT" in env0, "wall": round(time.time() - t0, 1), "rss_kb": rss[-1] if rss else None, "result": res, "dyn": dyn}) + "\n")
        print(time.strftime("%H:%M:%S"), tag, p, seed, res.get("status"), res.get("nodes"), res.get("time"), flush=True)
with ThreadPoolExecutor(NP) as ex: list(ex.map(go, JOBS))
