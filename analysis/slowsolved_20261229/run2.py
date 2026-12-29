"""両方の並びで遅い問題を先端で測り直す: python run.py スレッド 並べる本数 問題,問題 [--q=0,2,3] [--arm=名前:札=値;札=値] [--who=ours,highs] [--tl=600] [--src=作業木] [--reorder=1]  → res.jsonl・logs/ (続きから)
相対ギャップ 1e-4、種 1。並び q0 は元 (REORDER 既定)、q>0 は permute_mps.py の種 (当方は ENOMOTO_MIP_REORDER=0、--reorder=1 なら既定のまま)。1 つの (問題, 並び) の中は当方と HiGHS を続けて回し、先後を組ごとに入れ替える。計測中の印を置く。"""
import atexit, gzip, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
A = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
TH, PAR, P = int(A[0]), int(A[1]), A[2].split(","); Q = [int(x) for x in opt.get("q", "0,2,3").split(",")]; TL = int(opt.get("tl", 600)); SRC = Path(opt.get("src", M.parent / "es_slow")).resolve(); O = D / "res.jsonl"
an, _, av = opt.get("arm", "ours").partition(":"); AV = dict(x.split("=", 1) for x in av.split(";") if x); WHO = opt.get("who", "ours,highs").split(","); RO = "reorder" in opt; HN, _, HV = opt.get("hopt", "highs").partition(":")  # --hopt=名前:オプション=値;オプション=値 で HiGHS の部品を替える
G = Path(subprocess.run(["git", "-C", str(M), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()); MARK = G / "measuring"
if MARK.exists(): sys.exit("ほかの計測中: " + MARK.read_text())
if AV:
    from check_flags import check
    if bad := check(str(SRC), set(AV))[0]: sys.exit(f"この版にない札: {bad}")
MARK.write_text(f"pid {os.getpid()}\nwhat slowsolved\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
VER = subprocess.run(["git", "-C", str(SRC), "log", "-1", "--format=%h", "--abbrev=10", "--", "src"], capture_output=True, text=True).stdout.strip()
OURS = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
import enomoto_solver
print("SO", enomoto_solver.__file__, flush=True)
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),1e-4,None,int(sys.argv[3])); t=time.perf_counter()-t
print("RES "+json.dumps(dict(status=q["status"],objective=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=t,first=q.get("first_solution_time"))),flush=True)'''
done = {(r["p"], r["q"], r["th"], r["who"], r["ver"] if r["ver"] != "1.16.1" else "", r.get("ro", False), r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set(); CUT = "cut" in opt; CO = {"neos-911970": 54.7546, "neos-3627168-kasai": 988486.9, "app1-1": -3.0003, "supportcase33": -345.0345, "roll3000": 12888.711, "beasleyC3": 753.9246, "neos17": 0.149985, "neos-1122047": 160.9839}; L = threading.Lock(); PD = M / ".miplib_cache/perm"
def unit(u):
    i, p, q = u; mps = Path(rb.fetch(p, M / ".miplib_cache"))
    if q:
        PD.mkdir(exist_ok=True); s, mps = mps, PD / f"{p}__q{q}.mps"
        if not mps.exists(): subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(s), str(mps), str(q)], check=True)
    for w in WHO if i % 2 else WHO[::-1]:
        n = HN if w == "highs" else an
        if (p, q, TH, n, VER if w != "highs" else "", RO and w != "highs", TL) in done: continue
        env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env["OPENBLAS_NUM_THREADS"] = "1"
        if w == "highs": c = [sys.executable, str(D / "hs.py"), str(mps), str(TL), str(TH), *[x for x in HV.split(";") if x], *([f"objective_bound={CO[p]}"] if CUT else [])]
        else:
            env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=str(SRC / "python"), **AV)
            if CUT: env["ENOMOTO_MIP_CUTOFF"] = str(CO[p])
            if q and not RO: env["ENOMOTO_MIP_REORDER"] = "0"
            c = [sys.executable, "-c", OURS, str(mps), str(TL), str(TH)]
        t = time.time()
        try: out = subprocess.run(c, cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=TL + 300).stdout
        except subprocess.TimeoutExpired as e: out = (e.stdout or b"").decode(errors="replace")
        with gzip.open(D / f"logs/{p}__q{q}{'r' if RO else ''}_{TH}t_{n}_{VER if w != 'highs' else 'h'}.log.gz", "wt") as f: f.write(out)
        R = [l for l in out.splitlines() if l.startswith("RES ")]; r = json.loads(R[-1][4:]) if R else dict(status="crash", time=time.time() - t)
        r = dict(p=p, q=q, th=TH, who=n, par=PAR, tl=TL, ver=VER if w != "highs" else "1.16.1", **({"ro": True} if RO and w != "highs" else {}), **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M:%S"))
        with L: open(O, "a").write(json.dumps(r) + "\n"); print(r["at"], p, f"q{q}", f"{TH}T", n, r["status"], round(r["time"], 1), r.get("objective"), r.get("bound"), r.get("nodes"), flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(unit, [(i + j, p, q) for i, q in enumerate(Q) for j, p in enumerate(P)]))
print("### 済み")
