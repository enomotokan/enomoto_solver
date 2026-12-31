"""12 節: swap5.py。5 問の 4T・600 秒の終わりの解 (sol600.py) → bdh.py dual 60 秒"""
import json, os, subprocess, sys
R = "/home/user/p20"; O = R + "/e6"; PY = sys.executable; M = "/home/user/enomoto_solver/.git/measuring"
P = ["neos-5093327-huahum", "map10", "map16715-04", "neos-5188808-nattai", "supportcase40"]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env["OPENBLAS_NUM_THREADS"] = "1"
open(M, "w").write(f"pid {os.getpid()}\nwhat primal20 swap5\n"); import atexit; atexit.register(lambda: os.path.exists(M) and os.unlink(M))
for p in P:
    f, x = f"{R}/dl_sw/{p}.mps.gz", f"{O}/{p}.x"
    if not os.path.exists(x): r = subprocess.run([PY, R + "/sol600.py", R + "/e7src", f, x], env=dict(env, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0"), capture_output=True, text=True, cwd="/"); print(p, r.stdout.strip() or r.stderr[-400:], flush=True)
    try: r = subprocess.run([PY, "/home/user/enomoto_solver/analysis/primal20_20261229/tools/bdh.py", f, "dual", "60", x], env=env, capture_output=True, text=True, timeout=900, cwd="/"); L = r.stdout.strip().splitlines(); q = json.loads(L[-1]) if L else dict(err=r.stderr[-500:])
    except subprocess.TimeoutExpired: q = dict(err="壁 900 秒")
    q.update(p=p); open(O + "/swap5.jsonl", "a").write(json.dumps(q) + "\n"); print(p, json.dumps(q)[:900], flush=True)
