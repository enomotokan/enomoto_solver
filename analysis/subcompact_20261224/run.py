"""subcompact: 当方だけを作業表どおりに解く。python3 run.py jobs.json res.jsonl ログの置き場 python/ の置き場 [並列数 (既定 1)]
jobs.json は [[問題, 種, 秒, スレッド数, 札, {環境変数}], ...] (順に回す)。続きから回る。stderr は <ログの置き場>/<札>_<問題>_s<種>_t<T>.log.gz に残す。
環境変数 STOP_SECS を置くと、その秒数を過ぎたら組 (同じ問題・種の切と入) の切れ目で止まる (合間に push するため。もう一度同じ呼び方で続きから)。
並列数 1 のときは計測中の印 <git dir>/measuring を置く。並列数 > 1 は手間・割合・道筋を見る走り用 (秒は比べない)。"""
import atexit, gzip, json, os, signal, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]
J = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); L = Path(sys.argv[3]); L.mkdir(parents=True, exist_ok=True)
PY = sys.argv[4]; K = int(sys.argv[5]) if len(sys.argv) > 5 else 1
W = R / "scripts/run_miplib_benchmark.py"
key = lambda p, s, th, tag: (p, s, th, tag)
done = {key(r["problem"], r["seed"], r["threads"], r["tag"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
if K == 1:
    M = Path(subprocess.check_output(["git", "-C", str(R), "rev-parse", "--absolute-git-dir"], text=True).strip()) / "measuring"
    M.write_text(f"pid {os.getpid()}\nwhat subcompact {OUT.name}\n")
    atexit.register(lambda: M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n") and M.unlink())
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1")
lock = threading.Lock()
def one(j):
    p, s, tl, th, tag, ex = j
    if key(p, s, th, tag) in done: return
    env = dict(env0, ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS=str(th), **ex); t0 = time.time()
    c = [sys.executable, str(W), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", str(tl), "--threads", str(th)]
    # 出力はファイルで受け、wait4 で子の最大メモリ (KB) を取る
    with tempfile.TemporaryFile("w+") as fo, tempfile.TemporaryFile("w+") as fe:
        q = subprocess.Popen(c, env=env, stdout=fo, stderr=fe, cwd="/"); late = []
        T = threading.Timer(tl * 1.5 + 120, lambda: (late.append(1), q.kill())); T.start()
        try: _, st, ru = os.wait4(q.pid, 0); q.returncode = os.waitstatus_to_exitcode(st)
        except BaseException: q.kill(); raise
        finally: T.cancel()
        rc = "timeout" if late else q.returncode; fo.seek(0); fe.seek(0); out, err = fo.read(), fe.read()
    res = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc})
    with gzip.open(L / f"{tag}_{p}_s{s}_t{th}.log.gz", "wt") as f: f.write(err)
    with lock, open(OUT, "a") as f:
        f.write(json.dumps({"tag": tag, "problem": p, "seed": s, "threads": th, "tl": tl, "env": ex, "par": K, "rss_mb": round(ru.ru_maxrss / 1024), "result": res, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M")}) + "\n")
    print(tag, p, s, th, res.get("status"), res.get("objective"), round(res.get("time") or -1, 2), res.get("nodes"), flush=True)
T0 = time.time(); STOP = float(os.environ.get("STOP_SECS", "inf")); prev = None
if K == 1:
    for j in J:
        if (j[0], j[1], j[3]) != prev and time.time() - T0 > STOP: print("STOPPED", flush=True); sys.exit(0)
        prev = (j[0], j[1], j[3]); one(j)
else:
    with ThreadPoolExecutor(K) as ex: list(ex.map(one, J))
print("DONE", flush=True)
