"""根だけの走: python3 root.py 出力.jsonl 並列数 問題の一覧。腕 D = 既定、K = 停滞で止めない。最初の根のループの行だけ残す。続きから回る。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
W = os.environ.get("SS_WT", "/home/user/es_b"); C = "/home/user/enomoto_solver/.miplib_cache"
out, np, lst = sys.argv[1], int(sys.argv[2]), open(sys.argv[3]).read().split()
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
def one(p):
    for arm in "DK":
        if (p, arm) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_CUTSTOP_LOG="1")
        if arm == "K": env["ENOMOTO_MIP_STALL_HOLD"] = "1"
        try: r = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{C}/{p}.mps", "--time-limit", "60", "--threads", "1"], env=env, cwd="/", capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired: open(out, "a").write(json.dumps(dict(p=p, arm=arm, status="hang")) + "\n"); continue
        js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}
        L, stop = [], None
        for l in r.stderr.splitlines():
            if re.match(r"CUT(FRAC|MOVE|SEL|TK) |STALLHOLD ", l): L.append(l)
            elif l.startswith("CUTSTOP "): stop = json.loads(l[8:]); break
        stops = [json.loads(l[8:]) for l in r.stderr.splitlines() if l.startswith("CUTSTOP {")]
        open(out, "a").write(json.dumps(dict(p=p, arm=arm, status=x.get("status"), obj=x.get("objective"), time=x.get("time"), stop=stop, stops=[(s["reason"], s["rounds"], s["restarts"]) for s in stops], log=L)) + "\n")
        print(time.strftime("%H:%M:%S"), p, arm, x.get("status"), stop and (stop["reason"], stop["rounds"], stop["obj1"]), flush=True)
with ThreadPoolExecutor(np) as ex: list(ex.map(one, lst))
print("all done")
