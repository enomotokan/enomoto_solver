"""大きい問題の当方対 HiGHS の分担を回す: python run.py K (2026-12-01)。
shards.json の K 番目の (問題, ours|highs, 種, 秒) を順に 4 スレッドで解き、res_sK.jsonl に足す。途中から再開できる。ソルバーは同時に 1 つ。
当方は ENOMOTO_MIP_LOG=1 (既定の設定のまま、ほかの ENOMOTO_ は外す)、HiGHS は 1.15.1 (--worker-highs、output_flag 真・random_seed=種)。
ログは書いている間は /home/user/bigwork/logs/ に置き、終わったら gzip にして logs/ へ写す (3 MB を超えたら最初の 4000 行と最後の 1000 行だけ)。
最大 RSS は 0.5 秒ごとに子の木全体 (python の worker と子) の VmRSS の和の最大。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
k = int(sys.argv[1])
mine = json.loads((D / "shards.json").read_text())["shards"][k]
OUT = D / f"res_s{k}.jsonl"
W = Path("/home/user/bigwork/logs"); W.mkdir(parents=True, exist_ok=True)
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["solver"], r["seed"]))
HEAD = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
def tree_rss(pid):
    tot = 0.0; st = [pid]
    while st:
        q = st.pop()
        try:
            for l in open(f"/proc/{q}/status"):
                if l.startswith("VmRSS:"): tot += int(l.split()[1]) / 1024
            for t in os.listdir(f"/proc/{q}/task"):
                st += [int(c) for c in open(f"/proc/{q}/task/{t}/children").read().split()]
        except OSError:
            pass
    return tot
def keep(f):
    b = f.read_bytes(); z = gzip.compress(b)
    if len(z) > 3 << 20:
        ls = b.decode(errors="replace").splitlines()
        z = gzip.compress(("\n".join(ls[:4000] + [f"---- {len(ls) - 5000} 行を略 ----"] + ls[-1000:]) + "\n").encode())
    (LOGS / (f.name + ".gz")).write_bytes(z); f.unlink()
for p, kind, seed, tl in mine:
    if (p, kind, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "solver": kind, "seed": seed, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
        continue
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1", ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_T_MIP_SEED=str(seed))
    if kind == "highs": env["ENOMOTO_BENCH_HIGHS_OPT"] = f"random_seed={seed}"
    logf = W / f"{p}_{kind}_s{seed}.log"
    t0 = time.time(); peak = 0.0
    with open(logf, "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{kind}", str(mps), "--time-limit", str(tl), "--threads", "4"],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=lf, text=True)
        while pr.poll() is None:
            peak = max(peak, tree_rss(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); break
        out, _ = pr.communicate()
        lf.write(out)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    keep(logf)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "solver": kind, "seed": seed, "tl": tl, "result": res, "max_rss_mb": round(peak), "wall": round(time.time() - t0, 1),
                            "shard": k, "head": HEAD, "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, kind, seed, res.get("status"), res.get("time"), round(peak), flush=True)
