"""道筋の一致と RSS: 2 つの版を同じ (問題, 札) で続けて解き、状態・目的値・下界・ノード数・LP 反復・最大 RSS を残す。
python3 same.py 出力.jsonl 基準の版 新しい版 秒 並列 スレッド FINALDROP(0,1 をコンマで) [ENV=値 …]"""
import json, os, sys, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
OUT, A, B, TL, P, T, FD = Path(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5]), sys.argv[6], sys.argv[7].split(",")
EX = dict(a.split("=", 1) for a in sys.argv[8:])
WT = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb
L = list(json.load(open(WT / "analysis/csched_20261225/list240.json")))
done = {(r["problem"], r["v"], r["fd"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); lock = threading.Lock()
CODE = ("import sys,time,json,resource; sys.path.insert(0, sys.argv[1]); import run_miplib_benchmark as rb; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; "
        "m = rb._read_our_model_compat(bh, Path(sys.argv[2]))[0]; t=time.time(); r = m.solve(None, False, float(sys.argv[3]), None, None, int(sys.argv[4])); "
        "print(json.dumps(dict(st=r['status'], z=r.get('objective'), bd=r.get('best_bound', r.get('bound')), nodes=r['nodes'], it=r.get('lp_iterations', r.get('iterations')), sec=round(time.time()-t,2), rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)))")
def run(p):
    f = Path("/home/user/mps_bench") / f"{p}.mps"
    try: f = f if f.exists() else rb.fetch(p, WT / ".miplib_cache")
    except Exception: f = None
    if f is None: return
    for fd in FD:
        for v in (A, B):
            if (p, v, fd) in done: continue
            env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"/home/user/es_v/{v}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_FINALDROP=fd, **EX)
            try:
                pr = subprocess.run([sys.executable, "-c", CODE, str(WT / "scripts"), str(f), str(TL), T], env=env, capture_output=True, text=True, errors="replace", timeout=TL * 3 + 200)
                rec = json.loads(pr.stdout.strip().splitlines()[-1]) if pr.returncode == 0 else {"err": pr.stderr[-200:], "rc": pr.returncode}
            except Exception as e: rec = {"err": repr(e)[:80]}
            with lock: open(OUT, "a").write(json.dumps({"problem": p, "v": v, "fd": fd, **rec}) + "\n")
with ThreadPoolExecutor(P) as ex: list(ex.map(run, L))
print("SAME DONE")
