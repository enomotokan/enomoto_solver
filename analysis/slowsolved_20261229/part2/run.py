"""両方の並びで遅い問題を先端で測り直す: python run.py スレッド 並べる本数 問題,問題 [--q=0,2,3] [--arm=名前:札=値;札=値] [--who=ours,highs] [--tl=600] [--src=作業木] [--reorder=1]  → res.jsonl・logs/ (続きから)
相対ギャップ 1e-4、種 1。並び q0 は元 (REORDER 既定)、q>0 は permute_mps.py の種 (当方は ENOMOTO_MIP_REORDER=0、--reorder=1 なら既定のまま)。1 つの (問題, 並び) の中は当方と HiGHS を続けて回し、先後を組ごとに入れ替える。計測中の印を置く。
slowsolved の run.py の写し。違い: 置き場、ログの各行に秒を付ける、当方に診断 DEBUG_PRETIME・NODEPROF (解き方は変えない) を付ける。"""
import atexit, gzip, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[2]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
A = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
TH, PAR, P = int(A[0]), int(A[1]), A[2].split(","); Q = [int(x) for x in opt.get("q", "0,2,3").split(",")]; TL = int(opt.get("tl", 600)); SRC = Path(opt.get("src", M.parent / "es_slow")).resolve(); O = D / "res.jsonl"
an, _, av = opt.get("arm", "ours").partition(":"); AV = dict(x.split("=", 1) for x in av.split(";") if x); WHO = opt.get("who", "ours,highs").split(","); RO = "reorder" in opt
G = Path(subprocess.run(["git", "-C", str(M), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()); MARK = G / "measuring"
if MARK.exists(): sys.exit("ほかの計測中: " + MARK.read_text())
if AV:
    from check_flags import check
    if bad := check(str(SRC), set(AV))[0]: sys.exit(f"この版にない札: {bad}")
MARK.write_text(f"pid {os.getpid()}\nwhat slowsolved part2\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
VER = subprocess.run(["git", "-C", str(SRC), "log", "-1", "--format=%h", "--abbrev=10", "--", "src"], capture_output=True, text=True).stdout.strip()
OURS = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
import enomoto_solver
print("SO", enomoto_solver.__file__, flush=True)
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),1e-4,None,int(sys.argv[3])); t=time.perf_counter()-t
print("RES "+json.dumps(dict(status=q["status"],objective=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=t,first=q.get("first_solution_time"))),flush=True)'''
done = {(r["p"], r["q"], r["th"], r["who"], r["ver"] if r["who"] != "highs" else "", r.get("ro", False), r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set(); L = threading.Lock(); PD = M / ".miplib_cache/perm"
def stamped(c, env, lim):  # 出力の各行の頭に、起動からの秒を付ける (段の区切りを読むため)
    t0 = time.time(); P_ = subprocess.Popen(c, cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
    k = threading.Timer(lim, P_.kill); k.start(); L_ = [f"[{time.time() - t0:8.2f}] {l}" for l in P_.stdout]; P_.wait(); k.cancel(); return "".join(L_)
def unit(u):
    i, p, q = u; mps = Path(rb.fetch(p, M / ".miplib_cache"))
    if q:
        PD.mkdir(exist_ok=True); s, mps = mps, PD / f"{p}__q{q}.mps"
        if not mps.exists(): subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(s), str(mps), str(q)], check=True)
    for w in WHO if i % 2 else WHO[::-1]:
        n = "highs" if w == "highs" else an
        if (p, q, TH, n, VER if n != "highs" else "", RO and n != "highs", TL) in done: continue
        env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env["OPENBLAS_NUM_THREADS"] = "1"; env["PYTHONUNBUFFERED"] = "1"
        if w == "highs": c = [sys.executable, str(D.parent / "hs.py"), str(mps), str(TL), str(TH)]
        else:
            env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_PRETIME="1", ENOMOTO_MIP_NODEPROF="1", PYTHONPATH=str(SRC / "python"), **AV)
            if q and not RO: env["ENOMOTO_MIP_REORDER"] = "0"
            c = [sys.executable, "-c", OURS, str(mps), str(TL), str(TH)]
        t = time.time()
        out = stamped(c, env, TL + 300)
        with gzip.open(D / f"logs/{p}__q{q}{'r' if RO else ''}_{TH}t_{n}_{VER if n != 'highs' else 'h'}.log.gz", "wt") as f: f.write(out)
        R = [l.split("RES ", 1)[1] for l in out.splitlines() if "] RES " in l]; r = json.loads(R[-1]) if R else dict(status="crash", time=time.time() - t)
        r = dict(p=p, q=q, th=TH, who=n, par=PAR, tl=TL, ver=VER if n != "highs" else "1.16.1", **({"ro": True} if RO and n != "highs" else {}), **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M:%S"))
        with L: open(O, "a").write(json.dumps(r) + "\n"); print(r["at"], p, f"q{q}", f"{TH}T", n, r["status"], round(r["time"], 1), r.get("objective"), r.get("bound"), r.get("nodes"), flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(unit, [(i + j, p, q) for i, q in enumerate(Q) for j, p in enumerate(P)]))
print("### 済み")
