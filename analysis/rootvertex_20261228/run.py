"""python3 run.py 出力.jsonl 並列数 組 (small = 小さい始まり、敏感な上から 8 問・60 秒 / sel = 選ぶ側 種 1・2 / hold = 確かめる側 種 3 / cut = カットの前)。続きから回る。S_LIM 秒を過ぎたら新しい走を始めない"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
W = "/home/user/es_b"; C = "/home/user/enomoto_solver/.miplib_cache"; P = json.load(open("problems.json")); A = P["sens"] + P["ctrl"]
out, np, mode = sys.argv[1], int(sys.argv[2]), sys.argv[3]; lim = float(os.environ.get("S_LIM", 1e9)); t0 = time.time(); TL = os.environ.get("RV_TL", "60")
J = {"small": [(p, s, k) for p in P["sens"][:9] for s in (1, 2, 3, 4, 5) for k in (("t0", "t1", "t2", "t3", "t4", "t5", "t99") if s < 3 else ("t0",))], "sel": [(p, s, k) for p in A for s in (1, 2) for k in ("t0", "t1", "t2", "t3", "t4", "t5", "t99")], "hold": [(p, 3, k) for p in A for k in ("t0", "t6", "t7", "t8", "t9", "t10", "t99")], "cut": [(p, 1, k) for p in P["sens"][:5] for k in ("c1", "c2", "c3", "c4", "c5")]}[mode]
done = {(r["p"], r["seed"], r["k"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
def one(j):
    p, s, k = j
    if j in done or time.time() - t0 > lim: return
    env = {a: v for a, v in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_ROOT_VERTEX=k)
    r = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{C}/{p}.mps", "--time-limit", TL, "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=900)
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}
    rv = [json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("ROOTVERT {")]
    open(out, "a").write(json.dumps(dict(p=p, seed=s, k=k, status=x.get("status"), nodes=x.get("nodes"), obj=x.get("objective"), time=x.get("time"), rv=rv)) + "\n")
    print(time.strftime("%H:%M:%S"), *j, x.get("status"), x.get("nodes"), round(x.get("time") or 0, 1), [(v["res"], v["dx"], v["dbasis"], v["iters"], v["after"]["nfrac"]) for v in rv[:2]], flush=True)
with ThreadPoolExecutor(np) as ex: list(ex.map(one, J))
print("end")
