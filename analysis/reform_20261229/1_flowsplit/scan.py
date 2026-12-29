"""段 1 の数え: python scan.py 並列数 LP の上限秒 [問題 ...]。1 問 1 プロセス、結果は scan.jsonl (済みの問題は飛ばす)"""
import subprocess, sys, json, os, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); OUT = D + "/scan.jsonl"
if sys.argv[1] == "one":
    sys.path.insert(0, D); from fsplit import *
    p, tl = sys.argv[2], float(sys.argv[3]); t = time.time(); r = dict(p=p)
    def show(**k): r.update(k); print(json.dumps(r, default=float), flush=True)
    h, a, R, sw, NN = scan(p); show(n=a["n"], m=a["m"], nets=len(NN), nodes=sum(len(N.nodes) for N in NN), sw=len(sw), det=round(time.time() - t, 2)); base = None
    for s in (1, -1):
        Ps = plans(a, R, sw, NN, s); k = "+" if s > 0 else "-"; nc = ncol(Ps)
        show(**{"net" + k: len(Ps), "sink" + k: sum(len(P["per"]) for P in Ps), "col" + k: nc, "gain" + k: sum(P["gain"] for P in Ps)})
        if not Ps or nc > 1.5e6: continue
        if base is None: base = lpval(h, time_limit=tl); show(lp=base[0], lpst=base[1], lpt=round(base[2], 2))
        if base[1] != "Optimal": break
        g = extended(h, a, Ps); g.setOptionValue("time_limit", tl); g.run(); st = g.modelStatusToString(g.getModelStatus()); show(**{"lp" + k: g.getInfo().objective_function_value, "st" + k: st, "t" + k: round(g.getRunTime(), 2)})
    show(tot=round(time.time() - t, 1), done=1); sys.exit()
par, tl = int(sys.argv[1]), sys.argv[2]; C = D + "/../../../.miplib_cache/"
names = sys.argv[3:] or [l.strip() for l in open(D + "/names.txt")]; have = {json.loads(l)["p"] for l in open(OUT)} if os.path.exists(OUT) else set()
names = sorted((p for p in names if p not in have and os.path.exists(C + p + ".mps")), key=lambda p: os.path.getsize(C + p + ".mps"))
def one(p):
    try: o = subprocess.run([sys.executable, __file__, "one", p, tl], capture_output=True, text=True, timeout=float(tl) * 3 + 60); s, e = o.stdout, o.stderr[-300:]
    except subprocess.TimeoutExpired as x: s, e = (x.stdout or b"").decode(), "timeout"
    L = [l for l in s.splitlines() if l.startswith("{")]; r = json.loads(L[-1]) if L else dict(p=p)
    if not r.get("done"): r["err"] = e
    open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, names))
print("終わり", len(names))
