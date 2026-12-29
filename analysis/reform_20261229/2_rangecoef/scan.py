"""段 1 の数え: python scan.py raw|pre 並列数 [問題 ...]。1 問 1 プロセス、結果は scan_raw.jsonl・scan_pre.jsonl (済みは飛ばす)。
pre の問題は ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2 + STOP_PRESOLVED=2 で書き出し、RC_WORK に置いて数えたら消す。RC_PY は enomoto_solver の置き場 (既定はリポジトリの python/)"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); RT = D + "/../../.."; C = RT + "/.miplib_cache/"; W = os.environ.get("RC_WORK", "/tmp")
if sys.argv[1] == "one":
    from rc import *
    r = dict(p=sys.argv[2]); h = load(sys.argv[3]); a = arrays(h)
    def show(**k): r.update(k); print(json.dumps(r, default=float), flush=True)
    cnt, hit = scan(a); show(n=a["n"], m=a["m"], **cnt); show(gen_rows=scan(a, True)[0]["split_rows"], pairs=len(pairs(a)))
    if hit:
        b = lp(h); show(lp=b[0], lpst=b[1], lpt=b[2])
        if b[1] == "Optimal":
            o = [(i, c, [x]) for i, c, x, _ in hit if x]
            if o: q = lp(h, o); show(lp_one=q[0], st_one=q[1], t_one=q[2])
            q = lp(h, [(i, c, s) for i, c, _, s in hit]); show(lp_split=q[0], st_split=q[1], t_split=q[2])
    show(done=1); sys.exit()
where, par = sys.argv[1], int(sys.argv[2]); OUT = f"{D}/scan_{where}.jsonl"
have = {json.loads(l)["p"] for l in open(OUT)} if os.path.exists(OUT) else set()
names = [p for p in (sys.argv[3:] or open(D + "/../1_flowsplit/names.txt").read().split()) if p not in have]; names.sort(key=lambda p: os.path.getsize(C + p + ".mps"))
def one(p):
    f, r, t = C + p + ".mps", dict(p=p), time.time()
    if where == "pre":
        f = f"{W}/{p}.mps"; e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(PYTHONPATH=os.environ.get("RC_PY", RT + "/python"), LD_LIBRARY_PATH="/usr/local/lib", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=f, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="2", ENOMOTO_MIP_LOG="1")
        try: q = subprocess.run([sys.executable, D + "/../../rel240g_20261228/worker.py", "ours", C + p + ".mps", "120", "1", "1e-4"], env=e, cwd="/", capture_output=True, text=True, timeout=400); r["tight"] = [l.split("presolve: ")[1] for l in q.stderr.splitlines() if "presolve: tightened" in l or "presolve: merged" in l][:6]
        except subprocess.TimeoutExpired: pass
        r["pre_s"] = round(time.time() - t, 1)
    if not os.path.exists(f): r["err"] = "書き出しなし (前処理で解けたか時間切れ)"
    else:
        try: o = subprocess.run([sys.executable, __file__, "one", p, f], capture_output=True, text=True, timeout=200); s, e = o.stdout, o.stderr[-300:]
        except subprocess.TimeoutExpired as x: s, e = (x.stdout or b"").decode(), "timeout"
        L = [l for l in s.splitlines() if l.startswith("{")]; r.update(json.loads(L[-1]) if L else {})
        if not r.get("done"): r["err"] = e
        if where == "pre": os.remove(f)
    open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, names))
print("終わり", len(names))
