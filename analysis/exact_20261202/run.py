"""計測を回す: python run.py [plan.json] [res.jsonl]。plan.json の (問題, ソルバー, スレッド, 種, 秒) を順に解き、res.jsonl に足す。
途中から再開できる (同じ (問題, ソルバー, スレッド, 種) の行があれば飛ばす)。ソルバーは同時に 1 つ。1 回は worker.py の子プロセス。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
PL = Path(sys.argv[1]) if len(sys.argv) > 1 else D / "plan.json"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "res.jsonl"
runs = json.loads(PL.read_text())["runs"]
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["solver"], r["threads"], r["seed"]))


def rss_mb(pid):
    """子と孫の RSS の和"""
    try:
        out = subprocess.run(["ps", "-o", "rss=", "--ppid", str(pid), "-p", str(pid)], capture_output=True, text=True).stdout
        for c in subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split():
            out += subprocess.run(["ps", "-o", "rss=", "--ppid", c], capture_output=True, text=True).stdout
        return sum(int(x) for x in out.split()) / 1024
    except Exception:  # noqa: BLE001
        return 0.0


for p, solver, th, seed, tl in runs:
    if (p, solver, th, seed) in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    t0 = time.time(); peak = 0.0
    # 標準出力は一時ファイルに受ける。管 (PIPE) で受けると、履歴の長い回 (gen-ip002 など、JSON 1 行が 64KB を超える) で
    # worker が書き込みで止まり、こちらは終わりを待つので、tl + 900 秒で止めるまで待ち合いになる (はじめの計測の 4 回)
    tmp = tempfile.TemporaryFile(mode="w+")
    pr = subprocess.Popen([sys.executable, str(D / "worker.py"), solver, str(mps), str(tl), str(seed)], cwd=WT,
                          stdout=tmp, stderr=subprocess.DEVNULL, text=True)
    n = 0
    while pr.poll() is None:
        if n % 10 == 0:
            peak = max(peak, rss_mb(pr.pid))
        n += 1; time.sleep(0.5)
        if time.time() - t0 > tl + 900:
            subprocess.run(["pkill", "-9", "-P", str(pr.pid)]); pr.kill(); break
    pr.wait(); tmp.seek(0); out = tmp.read(); tmp.close()
    try:
        res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception:  # noqa: BLE001
        res = {"status": "crash", "returncode": pr.returncode}
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "solver": solver, "threads": th, "seed": seed, "tl": tl, "result": res, "max_rss_mb": round(peak),
                            "wall": round(time.time() - t0, 1), "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, solver, th, seed, res.get("status"), res.get("objective"), res.get("first_solution_time"), flush=True)
