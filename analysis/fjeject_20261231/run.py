"""python3 run.py 並列 スレッド 上限秒 種,種 腕の並び(d1,e,d2) 出力.jsonl [a|c]。同じ問題・同じ種の腕は同じ列で続けて回す (腕の順は組ごとに回す)。済んだ走は飛ばす"""
import sys, os, json, subprocess, re, threading
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(D + "/../.."); PY = os.environ.get("EJ_PY", "/home/user/es_cc/ej")
W = """import sys, json, time, math
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, *_ = bh._read_our_model(Path(sys.argv[1])); t = time.perf_counter(); q = m.solve(None, False, float(sys.argv[2]), 1e-4, None, int(sys.argv[3])); t = time.perf_counter() - t
f = lambda v: None if v is None or not math.isfinite(v) or abs(v) >= 1e29 else v
print(json.dumps(dict(status=q["status"], obj=f(q["objective"]), bound=f(q["best_bound"]), nodes=q["nodes"], time=round(t, 2))))"""
N, T, TL, SD, ARMS, OUT = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4].split(","), sys.argv[5].split(","), sys.argv[6]; P = json.load(open(D + "/probs.json"))[sys.argv[7] if len(sys.argv) > 7 else "a"]
done = {(r["p"], r["seed"], r["arm"]) for r in map(json.loads, open(OUT))} if os.path.exists(OUT) else set(); lk = threading.Lock()
def one(p, s, a):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=PY, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS=T)
    if a[0] == "e": env["ENOMOTO_MIP_FJ_EJECT"] = "1"
    r = subprocess.run([sys.executable, "-c", W, f"{R}/.miplib_cache/{p}.mps.gz", TL, T], env=env, capture_output=True, text=True)
    inc = re.findall(r"^MIP-INC (\S+) (\S+)$", r.stderr, re.M); o = json.loads(r.stdout.splitlines()[-1]) if r.stdout.strip() else dict(status="fail", err=r.stderr[-200:])
    o = dict(p=p, seed=s, arm=a, thr=int(T), tl=float(TL), **o, first=float(inc[0][0]) if inc else None, last=float(inc[-1][0]) if inc else None, ninc=len(inc))
    with lk: open(OUT, "a").write(json.dumps(o) + "\n")
def grp(i, p, s):
    k = i % len(ARMS)
    for a in ARMS[k:] + ARMS[:k]:
        if (p, s, a) not in done: one(p, s, a)
with ThreadPoolExecutor(N) as ex:
    for f in [ex.submit(grp, i, p, s) for i, (s, p) in enumerate((s, p) for s in SD for p in P)]: f.result()
