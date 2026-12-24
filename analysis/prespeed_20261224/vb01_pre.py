"""前処理だけを `ENOMOTO_MIP_VB01TICK` の 0 (前の形) と 1 で回し、VB01 のサブ MIP がどの上限で止まったかと、縮約の指紋・ログの一致を見る。
python3 vb01_pre.py <版の置き場> <出力 jsonl> <並列> <スレッド> <問題 ...>  (種 1、上限 600 秒、根の前で止める。続きから回る)"""
import hashlib, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
V, OUT, W, T, P = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5:]
done = {(r["problem"], r["arm"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
TIME = re.compile(r"\d+\.\d+ ?m?s\b|secs [\d.]+|_secs [\d.]+|\bt=[\d.]+ms|(?:expected|time left) Some\([\d.e+-]+\)"); LK = threading.Lock()
def mps(p):
    a = Path(f"/home/user/mps_bench/{p}.mps")
    return a if a.exists() else Path(__file__).resolve().parents[2] / f".miplib_cache/{p}.mps"
def run(j):
    p, arm = j
    if (p, arm, T) in done: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop", ENOMOTO_DEBUG_PRESOLVE_HASH="1", ENOMOTO_MIP_VB01TICK=arm)
    e = subprocess.run([sys.executable, str(V / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps(p)), "--time-limit", "600", "--threads", T], env=env, capture_output=True, text=True, errors="replace", cwd="/").stderr
    m = re.search(r"^PRETIME total=([\d.]+)", e, re.M); md = lambda L: hashlib.md5("\n".join(L).encode()).hexdigest()[:12]
    L = [TIME.sub("T", l) for l in e.splitlines() if l.startswith("MIP") and "memcap" not in l.lower()]
    r = dict(problem=p, arm=arm, threads=T, total=float(m[1]) if m else None, hash=md([l for l in e.splitlines() if "HASH" in l]), lines=md(L),
             vb=[(a, b, int(n), float(t), float(s)) for a, b, n, t, s in re.findall(r"sub-MIP stopped by the limit: (\w+), (\w+), (\d+) nodes, ([\d.e+-]+) ticks \(([\d.]+)s\)", e)])
    with LK, open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
with ThreadPoolExecutor(W) as ex: list(ex.map(run, [(p, a) for p in P for a in "01"]))
print("VBDONE")
