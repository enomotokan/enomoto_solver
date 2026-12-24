"""G1 をまとめる案の道筋を P58 で比べる (いまの .so とつまみ)。python3 g1_p58.py 出力.jsonl [並列 4]
既定を 40 秒走らせてノード数を決め、その 7 割をノード上限にして各腕を走らせる (def2 は既定のもう 1 本で、時計の揺れの対照)。続きから回る。"""
import json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1]); PAR = int(sys.argv[2]) if len(sys.argv) > 2 else 4
A = {"def": {}, "def2": {},
     "mrg": {"ENOMOTO_T_U_HYPER_ABORT": "0.1", "ENOMOTO_T_PRICE_LIST_DENSITY": "1", "ENOMOTO_T_DENSE_RHS_FRACTION": "1"},  # 打ち切り 0.1・PRICE はいつも一覧・右辺の門なし
     "deta": {"ENOMOTO_T_DENSE_ETA_FRACTION": "1"},       # 密 eta なし
     "xb35": {"ENOMOTO_T_XB_LIST_DENSITY": "0.35"},       # XB の一覧の境を EXPECTED_DENSE と同じ値に
     "big0": {"ENOMOTO_T_SPARSE_PATH_MIN_M": "0", "ENOMOTO_T_CHUZR_HEAP_ADAPTIVE_MIN_M": "1"}}  # 行数の境 300 を 2 つとも外す
P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json"))))
R = {(r["p"], r["a"]): r for r in map(json.loads, open(OUT))} if OUT.exists() else {}
lock = threading.Lock()
def go(p, a, tl, nl):
    if (p, a) in R: return R[p, a]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DYNCOUNT="lp", **A.get(a, {}), **({"ENOMOTO_MIP_NODE_LIMIT": str(nl)} if nl else {}))
    q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", str(tl), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    o = next((json.loads(l) for l in reversed(q.stdout.strip().splitlines()) if l.startswith("{")), {}); d = next((json.loads(l[9:]) for l in q.stderr.splitlines() if l.startswith("DYNCOUNT {")), {})
    r = R[p, a] = {"p": p, "a": a, "nl": nl, "status": o.get("status"), "key": [o.get("nodes"), d.get("lp_iters"), o.get("objective"), o.get("bound")], "t": o.get("time")}
    with lock: open(OUT, "a").write(json.dumps(r) + "\n"); print(p, a, r["status"], r["key"], r["t"], flush=True)
    return r
if __name__ == "__main__":
    with ThreadPoolExecutor(PAR) as x:
        nl = dict(zip(P, x.map(lambda p: max(1, int(0.7 * (go(p, "probe", 40, 0)["key"][0] or 0))), P)))
        list(x.map(lambda j: go(*j), [(p, a, 300, nl[p]) for p in P for a in A]))
    for a in list(A)[1:]:
        ok = [p for p in P if all(R[p, b]["status"] != "time_limit" and R[p, b]["key"][0] is not None for b in ("def", a))]
        bad = [p for p in ok if R[p, a]["key"] != R[p, "def"]["key"]]
        print("まとめ", a, "比べた", len(ok), "道筋が違う", len(bad), *bad)
