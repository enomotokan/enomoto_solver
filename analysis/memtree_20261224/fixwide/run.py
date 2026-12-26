"""固定済みの列がどれだけ残っているかの広さ (HEAD5 の依頼 2026-12-26): 240 問 + P58 を 1T・300 秒・種 1 で 4 本並べて回し、ログと最大 RSS を残す。
python3 run.py <版の python> <res.jsonl>。版は診断 `MIP: SHRINKROW` を足した計測用のもの (diag.patch)。秒は並べて回すので比べに使わない。続きから回る。"""
import concurrent.futures as cf, gzip, json, os, subprocess, sys, threading, time
from pathlib import Path
W = Path(__file__).resolve().parents[3]; O = Path(__file__).resolve().parent; OUT = Path(sys.argv[2]); L = threading.Lock()
P = (W / "analysis/rowsymh_20261210/probs240.txt").read_text().split()
P += sorted({j[0] for j in json.load(open(W / "analysis/v033_20261226/jobs_t1_s1.json"))} - set(P))
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODEPROF="1", PYTHONPATH=sys.argv[1])
avail = lambda: next(int(l.split()[1]) for l in open("/proc/meminfo") if l.startswith("MemAvailable")) / 1024
gate = threading.Lock()
def one(p):
    f = next((x for x in (W / f".miplib_cache/{p}.mps", Path(f"/home/user/miplib_dl/{p}.mps")) if x.exists()), None)
    if f is None: return
    with gate:
        while avail() < 4500: time.sleep(5)
        lg = O / f"logs/{p}.log"; e = open(lg, "wb")
        pr = subprocess.Popen([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "300", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=e, text=True, cwd="/")
        time.sleep(3)
    pk = 0
    def poll():
        nonlocal pk
        while pr.poll() is None:
            try: pk = max(pk, next(int(l.split()[1]) for l in open(f"/proc/{pr.pid}/status") if l.startswith("VmHWM")) // 1024)
            except Exception: pass
            time.sleep(0.5)
    th = threading.Thread(target=poll); th.start(); so = pr.stdout.read(); pr.wait(); th.join(); e.close()
    r = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {"status": f"crash {pr.returncode}"}); r.pop("trace", None)
    with gzip.open(str(lg) + ".gz", "wb") as g: g.write(lg.read_bytes())
    lg.unlink()
    with L, open(OUT, "a") as g: g.write(json.dumps({"problem": p, "rss": pk, "result": r}) + "\n")
with cf.ThreadPoolExecutor(4) as x: list(x.map(one, [p for p in P if p not in done]))
