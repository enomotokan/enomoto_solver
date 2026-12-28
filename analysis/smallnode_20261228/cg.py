"""小さな問題の木の命令数を関数ごとに採る (cachegrind、1T・種 1、節点の上限で止め、時計は 1/60)。命令だけを数える (キャッシュは見ない)。
python3 cg.py <版の python/> <出力の場所> <slowclk.so> <同時に回す本数> <問題:節点の上限,..> [NAME=値,..]
各問題を、節点の上限つきで 1 回は普段の速さ (<問題>.plain.json)、1 回は cachegrind の中で回す。両方のノード・目的値・下界・LP 反復が同じときだけ道筋が同じとみなす。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
P, O, CLK, J, PR = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), [x.split(":") for x in sys.argv[5].split(",")]
X = dict(kv.split("=", 1) for kv in sys.argv[6].split(",")) if len(sys.argv) > 6 else {}
R = "/home/user/enomoto_solver"; os.makedirs(O, exist_ok=True)
def one(j):
    (p, n), k = j; f = f"{O}/{p}.{k}"
    if os.path.exists(f + ".json"): return
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, PYTHONMALLOC="malloc", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=n, ENOMOTO_MIP_DYNCOUNT="lp", **X)
    env.update(LD_PRELOAD=CLK, SLOWCLK="60"); pre = ["valgrind", "--tool=cachegrind", "--cache-sim=no", f"--cachegrind-out-file={f}.cg"] if k == "cg" else []
    t = time.time()
    r = subprocess.run([*pre, sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", "100000", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-500:]})
    dc = next((json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("DYNCOUNT {")), {})
    d = dict(p=p, kind=k, limit=n, status=d.get("status"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), lp_iters=dc.get("lp_iters"), wall=round(time.time() - t, 1), err=d.get("err"))
    json.dump(d, open(f + ".json", "w")); print(json.dumps(d), flush=True)
    if k == "cg": open(f + ".txt", "w").write(subprocess.run(["cg_annotate", "--no-annotate", "--threshold=0.05", f + ".cg"], capture_output=True, text=True).stdout)
with ThreadPoolExecutor(J) as ex: list(ex.map(one, [(p, k) for k in ("plain", "cg") for p in PR]))
print("CGDONE")
