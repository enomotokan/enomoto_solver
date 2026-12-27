"""走ごとの定数のずれ (利用者向けの値 = sense × (ログの値) + ずれ) を root_lp_value から取る: python3 shift.py 一覧 → shift.json"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = "/home/user/es_b"
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_CUTSTOP_LOG="1")
    r = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "60", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=300)
    x = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1]); s = json.loads(re.search(r"^CUTSTOP (\{.*)", r.stderr, re.M)[1])
    return p, dict(shift=x["root_lp_value"] - s["sense"] * s["obj0"], user=x["root_lp_value"], obj0=s["obj0"], sense=s["sense"])
with ThreadPoolExecutor(3) as ex: d = dict(ex.map(one, open(sys.argv[1]).read().split()))
json.dump(d, open("shift.json", "w"), indent=0)
for p, v in d.items():
    if abs(v["shift"]) > 1e-6 * max(1, abs(v["user"])): print(p, v)
