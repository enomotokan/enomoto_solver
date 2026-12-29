"""ns1644855・ns1952667 の 4T・600 秒・種 1 の流れを、ENOMOTO_MIP_LOG=1 の全ログで見る (HEAD5 の 12-28 の依頼)。
使い方: python3 run1.py <問題> <腕> [NAME=val ...]。版は環境変数 W (既定 /home/user/es_rw5)。結果は res1.jsonl、ログは logs/<問題>_<腕>.log.gz。
解の値は sol/<問題>_<腕>.sol に書く (見つかったときだけ)。"""
import gzip, json, os, sys, time, threading
D = os.path.dirname(os.path.abspath(__file__)); W = os.environ.get("W", "/home/user/es_rw5")
p, arm = sys.argv[1], sys.argv[2]; extra = dict(a.split("=", 1) for a in sys.argv[3:])
TL = float(os.environ.get("TL", "600")); TH = int(os.environ.get("TH", "4"))
mps = os.environ.get("MPS", f"/home/user/nsx/{p}.mps.gz")
os.environ.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", **extra)
sys.path.insert(0, f"{W}/python"); sys.path.insert(0, f"{W}/scripts")
open("/home/user/enomoto_solver/.git/measuring", "w").write(str(os.getpid()))
try:
    import run_miplib_benchmark as rb
    from enomoto_solver import benchmark_highs as bh
    m, *_ = rb._read_our_model_compat(bh, __import__("pathlib").Path(mps))
    os.makedirs(f"{D}/logs", exist_ok=True); os.makedirs(f"{D}/sol", exist_ok=True)
    g = gzip.open(f"{D}/logs/{p}_{arm}.log.gz", "wb"); t0 = time.perf_counter()
    saved = os.dup(2); rfd, wfd = os.pipe(); os.dup2(wfd, 2); os.close(wfd)
    def tee():
        while True:
            c = os.read(rfd, 1 << 16)
            if not c: break
            g.write(c)
    th = threading.Thread(target=tee, daemon=True); th.start()
    try:
        r = m.solve(None, False, TL, None, None, TH)
    finally:
        sys.stderr.flush(); os.dup2(saved, 2); th.join(); os.close(rfd); g.close()
    t = time.perf_counter() - t0
    x = None
    for k in ("x", "values", "solution", "col_values"):
        if k in r and r[k] is not None: x = r[k]; break
    if x is not None and r.get("objective") is not None:
        names = None
        for k in ("col_names", "names"):
            if hasattr(m, k): names = getattr(m, k)() if callable(getattr(m, k)) else getattr(m, k)
        with open(f"{D}/sol/{p}_{arm}.sol", "w") as f:
            for j, v in enumerate(x):
                if abs(v) > 1e-9: f.write(f"{names[j] if names else j} {v}\n")
    row = dict(problem=p, arm=arm, env=extra, threads=TH, tl=TL, src=open(f"{W}/VERSION").read().strip(),
               result={k: r.get(k) for k in ("status", "objective", "best_bound", "nodes", "root_bound", "root_lp_value", "root_lp_time", "first_solution_time", "first_solution_objective")},
               keys=sorted(r.keys()), time=round(t, 2))
    open(f"{D}/res1.jsonl", "a").write(json.dumps(row) + "\n"); print(json.dumps(row))
finally:
    os.remove("/home/user/enomoto_solver/.git/measuring")
