"""既定の再スタートで、固定列を落とした後に根の LP の反復の上限 L が下がって尺度の写しが始まるかを数える (1T・種 1)。
python3 dfl.py 出力.jsonl <版>/python 秒 [並列]"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
OUT, V, TL, P = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
WT = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
L = json.load(open(WT / "analysis/csched_20261225/list240.json")); L = list(L) if not isinstance(L, dict) else list(L)
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set(); lock = threading.Lock()
CODE = ("import sys; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; r = m.solve(None, False, float(sys.argv[3]), None, None, 1); print('RES', r['status'], r['nodes'])")
KEY = re.compile(r"RESTART_DROP_FIXED|MIP: root LP basis|MIP: root LP size|MIP: root LP work|solving the root LP|G5SEQ scale")
def run(p):
    if p in done: return
    f = Path("/home/user/mps_bench") / f"{p}.mps"
    try: f = f if f.exists() else rb.fetch(p, WT / ".miplib_cache")
    except Exception as e: f = None
    if f is None: rec = {"problem": p, "err": "mps"}
    else:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_DEBUG_RACE="1")
        try:
            pr = subprocess.run([sys.executable, "-c", CODE, str(WT / "scripts"), str(f), str(TL)], env=env, capture_output=True, text=True, errors="replace", timeout=TL * 3 + 200)
            rec = {"problem": p, "res": pr.stdout.strip()[-60:], "lines": [l[:260] for l in pr.stderr.splitlines() if KEY.search(l)][:400]}
        except Exception as e: rec = {"problem": p, "err": repr(e)[:80]}
    with lock:
        open(OUT, "a").write(json.dumps(rec) + "\n"); print(p, rec.get("res", rec.get("err")), sum("RESTART_DROP_FIXED" in l for l in rec.get("lines", [])), flush=True)
with ThreadPoolExecutor(P) as ex: list(ex.map(run, L))
