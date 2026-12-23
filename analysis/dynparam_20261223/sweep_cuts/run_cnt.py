"""カットの値の一括の数え (../sweep_cuts.md): python3 run_cnt.py 結果.jsonl.gz [本数=4] [秒=120] [スレッド=1] [問題,問題,...] [環境変数=値 ...]
P58 (../jobs_dc2.json の問題) を種 1・ENOMOTO_MIP_DYNCOUNT=1 で解き、ログの DYNCUTS・DYNLP・DYNPROBE・DYNCOUNT の行と、固定費用網・NODECNT の判定の行だけを
結果に残す (ログ全体は残さない)。数えるだけなので並列に回す (秒は比べに使わない)。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
OUT = Path(sys.argv[1]); NP = int(sys.argv[2]) if len(sys.argv) > 2 else 4; TL = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0
TH = sys.argv[4] if len(sys.argv) > 4 else "1"; ONLY = [p for p in (sys.argv[5] if len(sys.argv) > 5 else "").split(",") if p]
EXTRA = dict(a.split("=", 1) for a in sys.argv[6:])
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PROB = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json"))))
if ONLY: PROB = ONLY
MARK = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat sweep_cuts {OUT.name}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(MAIN / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DYNCOUNT="1", ENOMOTO_MIP_THREADS=TH)
env.update(EXTRA)
KEEP = re.compile(r"^DYN|fixed-charge check|NODECNT root gate|panicked|cut loop.*stop")
lock = threading.Lock(); done = set()
if OUT.exists(): done = {json.loads(l)["problem"] for l in gzip.open(OUT, "rt")}
def one(p):
    if p in done: return
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", str(TL), "--threads", TH],
                           env=env, capture_output=True, text=True, timeout=TL * 2 + 120, cwd="/")
        out, err, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        out, err, rc = (e.stdout or b"").decode(), (e.stderr or b"").decode(), "timeout"
    res = next((json.loads(l) for l in reversed(out.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc})
    rec = {"problem": p, "tl": TL, "threads": int(TH), "result": res, "wall": round(time.time() - t0, 1), "lines": [l for l in err.splitlines() if KEEP.search(l)]}
    with lock:
        with gzip.open(OUT, "at") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(p, res.get("status"), res.get("nodes"), res.get("objective"), rec["wall"], len(rec["lines"]), flush=True)
with ThreadPoolExecutor(NP) as ex: list(ex.map(one, PROB))
