"""(analysis/cpsat_20261202/run.py を写したもの。子に OPENBLAS_NUM_THREADS=1 を渡す)
分担を回す: python run.py K [shards.json] [res_sK.jsonl]。shards.json の K 番目の (問題, ソルバー, スレッド, 種, 秒) を順に解き、res_sK.jsonl に足す。
途中から再開できる (同じ (問題, ソルバー, スレッド, 種) の行があれば飛ばす)。ソルバーは同時に 1 つ。1 回は worker.py の子プロセス。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
os.environ["OPENBLAS_NUM_THREADS"] = "1"
k = int(sys.argv[1])
SH = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "shards.json"
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else D / f"res_s{k}.jsonl"
mine = json.loads(SH.read_text())["shards"][k]
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["solver"], r["threads"], r["seed"]))


def rss_mb(pid):
    """子と孫の RSS の和 (worker.py → ソルバーの子プロセス)"""
    tot = 0.0
    try:
        out = subprocess.run(["ps", "-o", "rss=", "--ppid", str(pid), "-p", str(pid)], capture_output=True, text=True).stdout
        kids = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
        for c in kids:
            out += subprocess.run(["ps", "-o", "rss=", "--ppid", c], capture_output=True, text=True).stdout
        tot = sum(int(x) for x in out.split()) / 1024
    except Exception:  # noqa: BLE001
        pass
    return tot


for p, solver, th, seed, tl in mine:
    if (p, solver, th, seed) in done:
        continue
    for attempt in range(5):
        try:
            mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(30)
    else:
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "solver": solver, "threads": th, "seed": seed, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
        continue
    t0 = time.time(); peak = 0.0
    pr = subprocess.Popen([sys.executable, str(D / "worker.py"), solver, str(mps), str(tl), str(th), str(seed)], cwd=WT,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    n = 0
    while pr.poll() is None:
        if n % 10 == 0:
            peak = max(peak, rss_mb(pr.pid))
        n += 1; time.sleep(0.5)
        if time.time() - t0 > tl + 900:
            subprocess.run(["pkill", "-9", "-P", str(pr.pid)]); pr.kill(); break
    out, _ = pr.communicate()
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": pr.returncode}
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "solver": solver, "threads": th, "seed": seed, "tl": tl, "result": res, "max_rss_mb": round(peak),
                            "wall": round(time.time() - t0, 1), "shard": k, "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, solver, th, seed, res.get("status"), res.get("objective"), res.get("first_solution_time"), flush=True)
