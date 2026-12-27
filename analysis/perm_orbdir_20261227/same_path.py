"""働かない問題で道筋が既定と同じかを、ノードの上限で止めて見る。python3 same_path.py <作業木> <出力の置き場> <秒> <問題:上限> ...
既定 2 回 (d1・d2) と g の記録から秒を除き、最初に違う行を出す。秒は見ない (d1 と d2 も違えば、違いは札のせいとは言えない)"""
import os, re, subprocess, sys, json
from concurrent.futures import ThreadPoolExecutor
W, O, TL = sys.argv[1:4]; C = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.miplib_cache")); os.makedirs(O, exist_ok=True)
def run(j):
    p, n, t = j
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=n)
    if t == "g": e["ENOMOTO_MIP_ORBDIR"] = "g"
    r = subprocess.run([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{C}/{p}.mps", "--time-limit", TL, "--threads", "1"], env=e, cwd="/", capture_output=True, text=True)
    open(f"{O}/{p}_{t}.err", "w").write(r.stderr); js = [l for l in r.stdout.splitlines() if l.startswith("{")]
    return p, t, json.loads(js[-1]) if js else {}, [re.sub(r"\d+\.\d+ ?s\b|T=[\d.]+|\b(?:outer|solve) [\d.]+", "#", l) for l in r.stderr.splitlines() if "ORBDIR" not in l]
R = {}
with ThreadPoolExecutor(2) as ex:
    for p, t, r, l in ex.map(run, [(*a.split(":"), t) for a in sys.argv[4:] for t in ("d1", "d2", "g")]): R[p, t] = r, l
for a in sys.argv[4:]:
    p = a.split(":")[0]
    for t in ("d2", "g"):
        (r, x), (s, y) = R[p, "d1"], R[p, t]
        d = [k for k in ("status", "nodes", "objective", "bound", "root_bound", "root_lp_value") if r.get(k) != s.get(k)]
        i = next((i for i, (u, v) in enumerate(zip(x, y)) if u != v), None)
        print(p, "d1 と", t, "結果", "同じ" if not d else [(k, r.get(k), s.get(k)) for k in d], r.get("nodes"), "| 記録の行", len(x), len(y), "最初の違い", None if i is None else (i, x[i][:260], y[i][:260]), flush=True)
