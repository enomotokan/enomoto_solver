"""ERRENS のコードを消す前後で既定の道筋が同じかの確かめ。python3 cmp_removed.py 前の作業木 後の作業木 並列 [問題,...]
P58 の 1T で解けた問題 + irp・turia を 1T 種 1・上限 400 秒で解き、状態・ノード数・目的値・下界 を比べる。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
W = {"before": Path(sys.argv[1]), "after": Path(sys.argv[2])}
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = sys.argv[4].split(",") if len(sys.argv) > 4 else sorted({r["problem"] for r in map(json.loads, open(D / "res_p58.jsonl")) if r["threads"] == 1 and r["result"]["status"] == "optimal"} | {"irp", "neos-4413714-turia"})
def one(a):
    p, arm = a; w = W[arm]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(w / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    pr = subprocess.run([sys.executable, str(w / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "400", "--threads", "1"], cwd="/", env=env, capture_output=True, text=True)
    r = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    return p, arm, (r["status"], r["nodes"], r["objective"], r["bound"]), round(r["time"], 1)
with ThreadPoolExecutor(int(sys.argv[3])) as ex: R = list(ex.map(one, [(p, a) for p in P for a in W]))
bad = 0
with open(D / "res_cmp_removed.jsonl", "a") as f:
    for b, a in zip(R[::2], R[1::2]):
        same = b[2] == a[2]; bad += not same
        f.write(json.dumps({"problem": b[0], "same": same, "before": b[2:], "after": a[2:], "par": int(sys.argv[3])}) + "\n")
        if not same: print("違い", b, a, flush=True)
print(len(P), "問中 違い", bad)
