"""根の終わりの下界を腕ごとに比べる: python3 root.py <出力.jsonl> <並列> <秒> <問題,問題…> <腕名:名前=値+名前=値> … (腕 def は空)。1T・種 1〜K (環境の SEEDS、既定 1)・ENOMOTO_MIP_NODE_LIMIT=1。PYTHONPATH で使う版を決める"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
W = Path(__file__).resolve().parents[2]; O, N, T = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]); P = sys.argv[4].split(",")
A = {(x := a.split(":", 1))[0]: dict(e.split("=", 1) for e in x[1].split("+") if e) for a in sys.argv[5:]}
done = {(r["p"], r["arm"], r["seed"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_REORDER="0")
def go(t):
    p, a, s = t
    if t in done: return
    e = dict(base, ENOMOTO_T_MIP_SEED=str(s), **A[a]); t0 = time.time()
    try: r = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(T), "--threads", "1"], env=e, cwd="/", capture_output=True, text=True, timeout=T + 60); out, err = r.stdout, r.stderr
    except subprocess.TimeoutExpired: out, err = "", ""
    js = [l for l in out.splitlines() if l.startswith("{")]; d = json.loads(js[-1]) if js else {}
    log = [l[:200] for l in err.splitlines() if re.search(r"(IBAGG|DUALAGG|INTPROBE a|PAIRROW:|root LP|root bound)", l)]
    open(O, "a").write(json.dumps(dict(p=p, arm=a, seed=s, sec=round(time.time() - t0, 1), res=d, log=log[:25])) + "\n")
with ThreadPoolExecutor(N) as ex: list(ex.map(go, [(p, a, s) for p in P for s in range(1, int(os.environ.get("SEEDS", "1")) + 1) for a in A]))
