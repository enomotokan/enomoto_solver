"""腕の比べ (交互・直列): python cmp.py 仕事.json 結果.jsonl [並列 1]
仕事 = [[問題, スレッド, 秒, 種, 腕の名, {環境変数}], ...] (この順に流す。同じ (問題, 種) の腕は続けて置き、順を入れ替えておく)。途中から再開できる。
環境変数 RUN_SECS を過ぎたら、(問題, 種) の組の切れ目で止める (間に push するため。並列 1 の仕事だけ)。終わりまで済めば ALL_DONE を出す。
並列 > 1 は道筋の同じことを見る用 (秒は比べない)。計測の間は <git dir>/measuring を置く。版は PYTHONPATH (なければ入っている wheel)。"""
import concurrent.futures as cf, gzip, json, os, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
J = json.loads((D / sys.argv[1]).read_text()); OUT = D / sys.argv[2]; par = int(sys.argv[3]) if len(sys.argv) > 3 else 1
L = D / "logs"; L.mkdir(exist_ok=True); lk = threading.Lock()
git = lambda *a: subprocess.run(["git", *a], cwd=WT, capture_output=True, text=True).stdout.strip()
rev = git("rev-parse", "--short=10", "HEAD"); mark = Path(git("rev-parse", "--absolute-git-dir")) / "measuring"
key = lambda p, th, tl, s, t: (p, th, tl, s, t)
LIM, T00, stop = float(os.environ.get("RUN_SECS", "inf")), time.time(), [False]
done = {key(r["problem"], r["threads"], r["tl"], r["seed"], r["tag"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()


def one(kj):
    k_, (p, th, tl, seed, tag, e) = kj
    if key(p, th, tl, seed, tag) in done:
        return
    stop[0] |= (k_ == 0 or (J[k_ - 1][0], J[k_ - 1][3]) != (p, seed)) and time.time() - T00 > LIM
    if stop[0]:
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=str(th), ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_LOG="1", **e)
    t0 = time.time()
    try:
        q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                            "--time-limit", str(tl), "--threads", str(th)], cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 600)
        with gzip.open(L / f"{Path(sys.argv[2]).stem}_{tag}_{p}_s{seed}_t{th}_{tl:g}.log.gz", "wt") as f:
            f.write(q.stdout + "\n" + q.stderr)
        r = json.loads([l for l in q.stdout.splitlines() if l.startswith("{")][-1])
        r = {k: r.get(k) for k in ("status", "objective", "bound", "time", "nodes", "first_solution_time")}
    except Exception as ex:  # noqa: BLE001
        r = {"status": "crash", "error": repr(ex)[:300]}
    with lk, open(OUT, "a") as f:
        f.write(json.dumps(dict(problem=p, threads=th, tl=tl, seed=seed, tag=tag, env=e, rev=rev, wall=round(time.time() - t0, 1), result=r)) + "\n")
    print(p, seed, tag, r.get("status"), r.get("objective"), r.get("bound"), r.get("time"), r.get("nodes"), flush=True)


mark.write_text(f"pid {os.getpid()}\nwhat core2 cmp.py {sys.argv[1]}\n")
try:
    with cf.ThreadPoolExecutor(par) as ex:
        list(ex.map(one, enumerate(J)))
    print("STOP" if stop[0] else "ALL_DONE", flush=True)
finally:
    mark.unlink(missing_ok=True)
