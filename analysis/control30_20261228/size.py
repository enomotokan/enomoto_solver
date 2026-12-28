"""前処理後の大きさを SPPHULL なし・g で比べる: python3 size.py。cmp2.jsonl の問題 (×1 と q1、種 1)、1T。前処理の行が出たら止める"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = "/home/user/es_b"
ps = list(dict.fromkeys(json.loads(l)["p"] for l in open(D / "cmp2.jsonl")))
def one(a):
    p, h = a; env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SPPHULL=h)
    P = subprocess.Popen([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=env, cwd="/", stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    t = threading.Timer(150, P.kill); t.start(); r = dict(p=p, h=h)
    for l in P.stderr:
        if m := re.search(r"presolve: tightened (\d+) coefficients", l): r["coef"] = int(m[1])
        if m := re.search(r"presolve: rows \d+ -> (\d+), free columns \d+ -> (\d+), nonzeros \d+ -> (\d+)", l): r.update(rows=int(m[1]), cols=int(m[2]), nnz=int(m[3])); break
    P.kill(); P.wait(); t.cancel(); return r
with ThreadPoolExecutor(3) as ex, open(D / "size.jsonl", "w") as f:
    for r in ex.map(one, [(p, h) for p in ps for h in ("0", "g")]): f.write(json.dumps(r) + "\n"); f.flush()
