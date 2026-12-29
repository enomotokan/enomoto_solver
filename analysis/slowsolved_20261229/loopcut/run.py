"""案 A の測り: python3 run.py スレッド 並べる本数 腕,腕 --p=問題,問題 [--q=0,2] [--seed=1] [--tl=600] [--py=.so を写した python/] [--rev=1] → res.jsonl・logs/ (続きから)
腕: off = 変数なし、1・f = ENOMOTO_MIP_LOOPCUT の値、rs = 案 3 (COMPSPLIT_REBASIS=rs)、後ろに +nfig で ENOMOTO_MIP_NESTHS=nfig。
並び q0 は元、q>0 は permute_mps.py の種 (両腕 ENOMOTO_MIP_REORDER=0)。1 つの (問題, 並び, 種) の中は腕を続けて回し、順を組ごとに入れ替える。"""
import atexit, gzip, hashlib, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[2]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
A = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
TH, PAR, ARMS = int(A[0]), int(A[1]), A[2].split(","); P = opt["p"].split(",") if "p" in opt else open(opt["pf"]).read().split()
Q = [int(x) for x in opt.get("q", "0").split(",")]; SEED = [int(x) for x in opt.get("seed", "1").split(",")]; TL = float(opt.get("tl", 600)); PY = Path(opt.get("py", "/home/user/es_lc")).resolve(); O = D / opt.get("out", "res.jsonl"); REV = int(opt.get("rev", 0))
G = Path(subprocess.run(["git", "-C", str(M), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()); MARK = G / "measuring"
if MARK.exists(): sys.exit("ほかの計測中: " + MARK.read_text())
MARK.write_text(f"pid {os.getpid()}\nwhat loopcut\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
VER = hashlib.md5(next((PY / "enomoto_solver").glob("_core*.so")).read_bytes()).hexdigest()[:8]
RUN = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
import enomoto_solver
print("SO", enomoto_solver.__file__, flush=True)
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),1e-4,None,int(sys.argv[3])); t=time.perf_counter()-t
print("RES "+json.dumps(dict(status=q["status"],objective=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=t))),flush=True)'''.replace('t))),flush','t)),flush')
key = lambda r: (r["p"], r["q"], r["seed"], r["th"], r["arm"], r["ver"], r["tl"])
done = {key(json.loads(l)) for l in open(O)} if O.exists() else set(); L = threading.Lock(); PD = M / ".miplib_cache/perm"
def one(p, q, sd, arm, mps):
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONUNBUFFERED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(sd), PYTHONPATH=str(PY))
    a, _, n = arm.partition("+")
    if a == "rs": env["ENOMOTO_MIP_COMPSPLIT_REBASIS"] = "rs"
    elif a != "off": env["ENOMOTO_MIP_LOOPCUT"] = a
    if n: env["ENOMOTO_MIP_NESTHS"] = n
    if q: env["ENOMOTO_MIP_REORDER"] = "0"
    t0 = time.time(); c = subprocess.Popen([sys.executable, "-c", RUN, str(mps), str(TL), str(TH)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
    k = threading.Timer(TL + 300, c.kill); k.start(); out = "".join(f"[{time.time() - t0:8.2f}] {l}" for l in c.stdout); c.wait(); k.cancel()
    R = [l.split("RES ", 1)[1] for l in out.splitlines() if "] RES " in l]; r = json.loads(R[-1]) if R else dict(status="crash", time=time.time() - t0)
    cut = sum("-> leave the loop true" in l for l in out.splitlines()); res = out.count("LOOPCUT: the cut loop resumed")
    if TH and (len(P) < 20 or cut or not R):
        with gzip.open(D / f"logs/{p}__q{q}s{sd}_{TH}t_{arm}_{VER}.log.gz", "wt") as f: f.write(out)
    r = dict(p=p, q=q, seed=sd, th=TH, arm=arm, par=PAR, tl=TL, ver=VER, left=cut, resumed=res, **r, at=time.strftime("%m-%d %H:%M:%S"))
    with L: open(O, "a").write(json.dumps(r) + "\n"); print(r["at"], p, f"q{q} s{sd} {TH}T", arm, r["status"], round(r["time"], 1), r.get("objective"), r.get("nodes"), "切り上げ", cut, "続き", res, flush=True)
def unit(u):
    i, p, q, sd = u; mps = Path(rb.fetch(p, M / ".miplib_cache"))
    if q:
        PD.mkdir(exist_ok=True); s, mps = mps, PD / f"{p}__q{q}.mps"
        if not mps.exists(): subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(s), str(mps), str(q)], check=True)
    for arm in (ARMS if (i + REV) % 2 == 0 else ARMS[::-1]):
        if (p, q, sd, TH, arm, VER, TL) not in done: one(p, q, sd, arm, mps)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(unit, [(i, p, q, sd) for i, (sd, q, p) in enumerate((sd, q, p) for sd in SEED for q in Q for p in P)]))
print("### 済み", flush=True)
