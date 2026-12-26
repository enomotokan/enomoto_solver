"""試作 `ENOMOTO_MIP_FINALDROP` の切・入の命令数 (cachegrind、時計は 1/60、1T、種 1)。固定の多い 15 問のうち、詰めに入り、根を終えられるもの。
python3 analysis/finaldrop_20261226/ir.py 出力.jsonl <版>/python [並列 3]   続きから回る。
解き切らない問題はノードの上限を 2 つ置き、差から木の 1 ノードあたりを出す (同じ腕なら上限までの道筋は同じ)。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
OUT, V, P = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3
WT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
JOBS = [("drayage-100-23", 0), ("neos-3083819-nubu", 0), ("neos-960392", 0), ("neos8", 0), ("neos-933966", 0), ("30n20b8", 0),
        ("traininstance6", 1), ("traininstance6", 1000), ("fast0507", 1), ("fast0507", 100), ("rail507", 1), ("rail507", 100),
        ("supportcase12", 1), ("supportcase12", 50), ("map10", 1), ("map10", 6), ("neos-3402294-bobin", 0)]
SO = "/tmp/slowclk_finaldrop.so"
subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", SO, str(WT / "analysis/lbskip_20261226/slowclk.c"), "-ldl"], check=True)
done = {(r["problem"], r["lim"], r["fd"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); lock = threading.Lock()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, 600.0, None, None, 1); print({k: v for k, v in r.items() if isinstance(v, (int, float, str))})")
def run(j):
    p, lim, fd = j
    if j in done: return
    f = Path("/home/user/mps_bench") / f"{p}.mps"; f = f if f.exists() else rb.fetch(p, WT / ".miplib_cache")
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, LD_PRELOAD=SO, SLOWCLK="60", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_FINALDROP_LOG="1")
    if fd: env["ENOMOTO_MIP_FINALDROP"] = "1"
    if lim: env["ENOMOTO_MIP_NODE_LIMIT"] = str(lim)
    pr = subprocess.run(["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null", sys.executable, "-c", CODE, str(WT / "scripts"), str(f)], env=env, capture_output=True, text=True, cwd="/")
    r = next((eval(l, {"inf": float("inf"), "nan": float("nan")}) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": pr.stderr[-500:]})
    ir = re.search(r"I\s+refs:\s+([\d,]+)", pr.stderr)
    rec = {"problem": p, "lim": lim, "fd": fd, "ir": int(ir[1].replace(",", "")) if ir else None, "drops": (pr.stderr + pr.stdout).count("MIP: FINALDROP: "), **{k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "lp_iterations", "err")}}
    with lock:
        open(OUT, "a").write(json.dumps(rec) + "\n"); print(p, lim, fd, rec["status"], rec["nodes"], rec["lp_iterations"], rec["ir"], rec["drops"], flush=True)
with ThreadPoolExecutor(P) as ex: list(ex.map(run, [(p, l, fd) for p, l in JOBS for fd in (0, 1)]))
