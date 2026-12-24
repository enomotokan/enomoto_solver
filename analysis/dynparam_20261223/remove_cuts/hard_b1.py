"""束 b1 の暴走の確かめ: P58 の外の難しい問題 (../../removeA_20261224/hard.py の 20 問) を既定と b1 で 1T・300 秒。python3 hard_b1.py 作業木 [腕,腕=def,b1] [種=1]
同じ問題の 2 腕を同時に、2 問ずつ並べて走らせる (秒は目安、暴走・メモリ・解と下界を見る)。res_hard_b1.jsonl に足す (続きから回る)。メモリは子プロセスの最大の RSS。"""
import json, os, re, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]; WT = Path(sys.argv[1]); AR = (sys.argv[2] if len(sys.argv) > 2 else "def,b1").split(","); SEED = sys.argv[3] if len(sys.argv) > 3 else "1"
src = (D / "run_b.py").read_text(); ns = {}; exec("T = " + src.split("\nT = ", 1)[1].split("\nARMS")[0], ns); ALL = ns["ALL"]
P = re.search(r'or "([^"]+)"\.split', (D.parents[1] / "removeA_20261224/hard.py").read_text())[1].split()
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "res_hard_b1.jsonl"; done = {(r["tag"], r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); L = threading.Lock()
LOG = Path(tempfile.mkdtemp(prefix="hardb1_")); print("ログ", LOG, len(P), "問", flush=True)
def one(a, p):
    if (a, p, SEED) in done: return
    mps = rb.fetch(p, MAIN / ".miplib_cache"); env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_LOG="1", **ALL[a])
    o, e = LOG / f"{p}_{a}.out", LOG / f"{p}_{a}.err"; t0 = time.time()
    with open(o, "w") as fo, open(e, "w") as fe:
        q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"], env=env, stdout=fo, stderr=fe, cwd="/")
        k = threading.Timer(600, q.kill); k.start(); _, st, ru = os.wait4(q.pid, 0); k.cancel(); q.returncode = st
    js = [l for l in o.read_text().splitlines() if l.startswith("{")]; res = json.loads(js[-1]) if js else {"status": f"crash {st}"}
    with L, open(OUT, "a") as f: f.write(json.dumps({"tag": a, "problem": p, "seed": SEED, "env": ALL[a], "result": res, "wall": round(time.time() - t0, 1), "rss_mb": ru.ru_maxrss // 1024, "panic": "panicked" in e.read_text()}) + "\n")
def go(p):
    rb.fetch(p, MAIN / ".miplib_cache")
    with ThreadPoolExecutor(len(AR)) as x: list(x.map(lambda a: one(a, p), AR))
with ThreadPoolExecutor(2) as ex: list(ex.map(go, P))
R = {(r["tag"], r["problem"]): r for r in map(json.loads, open(OUT)) if r["seed"] == SEED}
for p in P:
    print(p, *(" | {} {} 秒{} 解{} 界{} 節{} {}MB{}".format(a, r["result"]["status"], r["wall"], r["result"].get("objective"), r["result"].get("bound"), r["result"].get("nodes"), r["rss_mb"], " PANIC" if r["panic"] else "") for a in AR if (r := R.get((a, p)))))
