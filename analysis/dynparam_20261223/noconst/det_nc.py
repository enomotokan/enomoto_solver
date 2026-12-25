"""1T の決定性: python3 det_nc.py [印] → 印 (省くと既定) で同じ問題を 2 回ずつ解き、ノード数・解・下界が一致するかを見る。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
sys.path.insert(0, str(MAIN / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env |= {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(MAIN / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "3", **({"ENOMOTO_MIP_NOCONST": sys.argv[1]} if len(sys.argv) > 1 else {})}
for p in ["qiu", "roll3000", "rout", "swath1", "eil33-2", "neos-911970"]:
    v = []
    for _ in range(2):
        o = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", "300", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/").stdout
        r = json.loads(o.strip().splitlines()[-1]); v.append([r[k] for k in ("status", "nodes", "objective", "bound")])
    print(p, "一致" if v[0] == v[1] else "不一致", *v, flush=True)
