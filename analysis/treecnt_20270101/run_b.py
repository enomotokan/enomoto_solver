"""B: 木の分離の予算。python3 run_b.py <腕>[_s種] [秒=300] [問題 ...]。4 本並べ (1 本 1T)。結果は b.jsonl、軌跡は traj/<腕>_<問題>.txt.gz、ログは logs/ (git に入れない)。続きから回る。"""
import gzip, json, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from common import D, mark, start
from probs import ALL
T, L, R = "ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC", "ENOMOTO_T_MIP_TREE_SEP_LP_FRAC", "ENOMOTO_T_MIP_TREE_SEP_RATE"
ARMS = {"def": {}, "x2": {T: "0.2", L: "0.5"}, "x4": {T: "0.4", L: "1.0"}, "inf": {T: "1e9", L: "0"}, "all": {T: "1e9", L: "0", R: "0"}}
arm = sys.argv[1]; base, _, sd = arm.partition("_s"); TL = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0; P = sys.argv[3:] or ALL; OUT = D / "b.jsonl"; mark("B " + arm); (D / "traj").mkdir(exist_ok=True); (D / "logs").mkdir(exist_ok=True)
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def one(p):
    if (p, arm) in done: return
    t = time.time(); pr = start(p, ARMS[base] | ({"ENOMOTO_T_MIP_SEED": sd} if sd else {}) | {"ENOMOTO_MIP_TREESEP_DIAG": "0.25", "ENOMOTO_MIP_DENSECUT_DIAG": "1"}, TL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT); k = threading.Timer(TL * 1.5 + 120, pr.kill); k.start(); out = pr.stdout.read(); rc = pr.wait(); k.cancel()
    res = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc}); tr = [l for l in out.splitlines() if l.startswith("TSDIAG")]
    with gzip.open(D / "traj" / f"{arm}_{p}.txt.gz", "wt") as f: f.write("\n".join(tr) + "\n")
    with gzip.open(D / "logs" / f"{arm}_{p}.log.gz", "wt") as f: f.write(out)
    tk = [l for l in out.splitlines() if l.startswith("MIP: TICKS cpu")]
    with open(OUT, "a") as f: f.write(json.dumps(dict(problem=p, arm=arm, tl=TL, wall=round(time.time() - t, 1), ticks=float(re.search(r"total (\S+)", tk[-1])[1]) if tk else None, result={a: b for a, b in res.items() if not isinstance(b, (list, dict))})) + "\n")
    print(arm, p, res.get("status"), res.get("time"), res.get("nodes"), res.get("bound"), len(tr), flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))
