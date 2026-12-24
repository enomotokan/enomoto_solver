"""8 値を消す前 (b8) と消した後 (n8) の版の道筋の照合: python3 v8.py 問題の表.json res.jsonl 作業木b 作業木n。1T、300 秒、4 並列。
b・n を 1 回ずつ走らせ、解けて一致した組はそこで終わり、違いか時間切れの組だけ b をもう 1 回 (b2) 走らせて既定どうしの揺れと比べる。
ログは logs/<res_ の後の名前>_<腕>_<問題>_s<種>.log.gz。最大の RSS (MB) も残す。"""
import gzip, json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = Path(sys.argv[2]); WT = {"b": Path(sys.argv[3]), "b2": Path(sys.argv[3]), "n": Path(sys.argv[4])}
sys.path.insert(0, str(WT["b"] / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
K = ("status", "nodes", "objective", "root_bound")
done = {(r["problem"], r["seed"], r["arm"]): r for r in map(json.loads, open(OUT))} if OUT.exists() else {}
def one(p, s, a):
    if (p, s, a) in done: return done[p, s, a]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; w = WT[a]
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(w / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1")
    with tempfile.TemporaryFile("w+") as o, tempfile.TemporaryFile("w+") as e:
        q = subprocess.Popen([sys.executable, str(w / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "300", "--threads", "1"], env=env, stdout=o, stderr=e, cwd="/")
        hwm = 0; t0 = time.time()
        while q.poll() is None:
            try: hwm = max(hwm, next(int(l.split()[1]) for l in open(f"/proc/{q.pid}/status") if l.startswith("VmHWM")))
            except (OSError, StopIteration): pass
            if hwm > 3.5 * (1 << 20) or time.time() - t0 > 510: q.kill(); q.wait(); break
            time.sleep(0.2)
        o.seek(0); e.seek(0); r = next((json.loads(l) for l in o.read().splitlines()[::-1] if l.startswith("{")), {"status": f"crash {q.returncode}"}); t = e.read()
    with gzip.open(D / f"logs/{OUT.stem[4:]}_{a}_{p}_s{s}.log.gz", "wt") as f: f.write(t)
    x = {"problem": p, "seed": s, "arm": a, "hwm_mb": hwm // 1024, "result": r}
    open(OUT, "a").write(json.dumps(x) + "\n"); return x
def go(j):
    p, s = j; b, n = one(p, s, "b")["result"], one(p, s, "n")["result"]
    if not (b["status"] == n["status"] == "optimal" and all(b.get(k) == n.get(k) for k in K)): one(p, s, "b2")
with ThreadPoolExecutor(4) as ex: list(ex.map(go, json.load(open(sys.argv[1]))))
