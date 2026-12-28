"""案 n の机上の数え: 締めた連続列を、同じ行にあるものどうしの塊に分け、塊 1 つだけを締めたときの前処理後の大きさを、なし・全部と比べる: python3 blocks.py
札 b と ENOMOTO_T_MIP_SPPHULL_BLOCK を使う。塊が 44 を超える問題は等間隔に 24 個。前処理の行が出たら止める。1T・種 1 → blocks.jsonl"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = "/home/user/es_b"
ps = list(dict.fromkeys(json.loads(l)["p"].split("__")[0] for l in open(D / "cmp2.jsonl"))) + ["control20-5-10-5", "control30-5-10-4"]
def one(a):
    p, h, b = a; env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SPPHULL=h)
    if b >= 0: env["ENOMOTO_T_MIP_SPPHULL_BLOCK"] = str(b)
    P = subprocess.Popen([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], env=env, cwd="/", stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    t = threading.Timer(150, P.kill); t.start(); r = dict(p=p, h=h, b=b)
    for l in P.stderr:
        if m := re.search(r"SPPHULL blocks (\d+)", l): r["blocks"] = int(m[1])
        if m := re.search(r"(\d+) continuous columns tightened", l): r["tight"] = int(m[1])
        if m := re.search(r"presolve: rows \d+ -> (\d+), free columns \d+ -> (\d+), nonzeros \d+ -> (\d+)", l): r.update(rows=int(m[1]), cols=int(m[2]), nnz=int(m[3])); break
    P.kill(); P.wait(); t.cancel(); return r
with ThreadPoolExecutor(4) as ex, open(D / "blocks.jsonl", "w") as f:
    A = list(ex.map(one, [(p, h, -1) for p in ps for h in ("0", "gb")])); J = []
    for r in A:
        f.write(json.dumps(r) + "\n"); n = r.get("blocks", 0)
        if n > 1: J += [(r["p"], "gb", i) for i in (range(n) if n <= 44 else [i * n // 24 for i in range(24)])]
    for r in ex.map(one, J): f.write(json.dumps(r) + "\n"); f.flush()
