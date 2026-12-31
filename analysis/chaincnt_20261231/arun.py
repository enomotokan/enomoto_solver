"""A (上限): 今の既定・1T・種 1 で解き、最後の解の秒と終わりの秒を取る。python3 arun.py 並列 上限秒 出力.jsonl 問題 ...
終わりの解は /home/user/es_cc/sol/<問題>.x に置き、B の点に使う (コミットしない)。版は CC_PY (既定 /home/user/es_cc/base)"""
import sys, os, json, subprocess, re
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(D + "/../.."); PY = os.environ.get("CC_PY", "/home/user/es_cc/base"); SOL = "/home/user/es_cc/sol"
W = """import sys, json, time, math
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, *_ = bh._read_our_model(Path(sys.argv[1])); t = time.perf_counter(); q = m.solve(None, False, float(sys.argv[2]), 1e-4, None, 1); t = time.perf_counter() - t
f = lambda v: None if v is None or not math.isfinite(v) or abs(v) >= 1e29 else v
if q["x"] is not None and len(q["x"]) and f(q["objective"]) is not None: open(sys.argv[3], "w").write("\\n".join(repr(float(v)) for v in q["x"]))
print(json.dumps(dict(status=q["status"], obj=f(q["objective"]), bound=f(q["best_bound"]), nodes=q["nodes"], time=round(t, 2), root=f(q.get("root_lp_time")))))"""
def one(p):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=PY, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_T_MIP_SEED="1")
    r = subprocess.run([sys.executable, "-c", W, f"{R}/.miplib_cache/{p}.mps.gz", sys.argv[2], f"{SOL}/{p}.x"], env=env, capture_output=True, text=True)
    inc = [(float(a), float(b)) for a, b in re.findall(r"^MIP-INC (\S+) (\S+)$", r.stderr, re.M)]
    o = json.loads(r.stdout.splitlines()[-1]) if r.stdout.strip() else dict(status="fail", err=r.stderr[-200:])
    k = max(1, len(inc) // 40); o = dict(p=p, tl=float(sys.argv[2]), **o, ninc=len(inc), first=inc[0][0] if inc else None, last=inc[-1][0] if inc else None, inc=inc[::k] + inc[-1:])
    open(sys.argv[3], "a").write(json.dumps(o) + "\n")
if __name__ == "__main__":
    os.makedirs(SOL, exist_ok=True)
    with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(one, sys.argv[4:]))
