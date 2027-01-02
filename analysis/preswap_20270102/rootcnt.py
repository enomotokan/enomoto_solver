"""根の LP の値を版・札の腕ごとに数える: python3 rootcnt.py <出力.jsonl> <秒> <並列> <一覧> <腕=python の道[,環境変数=値…]> …
根の LP が出たらすぐ止める (自分が始めたプロセスだけ)。1T・種 1。緩めた行の数と最大の量 (ENOMOTO_DEBUG_ROWERR) も控える。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
out, tl, K, lst = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4]; L = threading.Lock()
A = {a.split("=", 1)[0]: a.split("=", 1)[1].split(",") for a in sys.argv[5:]}; P = list(dict.fromkeys(open(lst).read().split()))
def one(t):
    p, a = t; py, *kv = A[a]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_DEBUG_ROWERR="1") | dict(x.split("=") for x in kv)
    q = subprocess.Popen(["python3", "analysis/rel240g_20261228/worker.py", "ours", f".miplib_cache/{p}.mps", str(tl), "1", "1e-4"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", env=env)
    r = dict(p=p, arm=a, lp=None, size=None, rows={}, spars=[], nopre=0); w = {}; t0 = time.time(); k = threading.Timer(tl + 30, q.kill); k.start()
    for l in q.stdout:
        if l.startswith("ROWERR_LP"): m = re.match(r"ROWERR_LP: row (\d+) .* by (\S+)", l); w[m[1]] = max(w.get(m[1], 0), float(m[2]))
        elif "PROPROW s:" in l: r["spars"].append(re.search(r"rewrote (\d+) rows \(nonzeros (\d+ -> \d+)", l).groups())
        elif "without presolve" in l: r["nopre"] += 1
        elif m := re.match(r"MIP: root LP size: (.*)", l): r["size"] = m[1].strip(); break
        elif m := re.match(r"MIP: root LP (-?[\d.]+e-?\d+) \((\d+) it", l): r["lp"] = m[1]; r["it"] = int(m[2])
        elif l.startswith('{"status"'): r["st"] = json.loads(l)["status"]; r["obj"] = json.loads(l).get("objective")
    q.kill(); q.wait(); k.cancel(); r |= dict(nrel=len(w), relmax=max(w.values(), default=0), t=round(time.time() - t0, 1)); del r["rows"]
    with L: open(out, "a").write(json.dumps(r) + "\n")
with ThreadPoolExecutor(K) as ex: list(ex.map(one, [(p, a) for p in P if os.path.exists(f".miplib_cache/{p}.mps") for a in A]))
