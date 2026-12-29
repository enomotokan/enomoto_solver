"""案 3 (ENOMOTO_MIP_COMPSPLIT_REBASIS) の計測: python run.py 並べる本数 作業木 腕,腕 [--q=0,2,3] [--seed=1,2,3] [--p=問題,問題] [--tl=600]  → res.jsonl・logs/ (続きから)
1T、相対ギャップ 1e-4。同じ (問題, 並び, 種) の腕を続けて並べ、先後を組ごとにずらす。腕 off は変数なし。並び・ログの形は part2/run.py と同じ。"""
import atexit, gzip, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[2]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
A = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
PAR, SRC, ARMS = int(A[0]), Path(A[1]).resolve(), A[2].split(","); I = lambda k, d: [int(x) for x in opt.get(k, d).split(",")]; TL = int(opt.get("tl", 600)); O = D / "res.jsonl"
G = Path(subprocess.run(["git", "-C", str(M), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()); MARK = G / "measuring"
if MARK.exists(): sys.exit("ほかの計測中: " + MARK.read_text())
MARK.write_text(f"pid {os.getpid()}\nwhat slowsolved rebasis\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
OURS = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
import enomoto_solver
print("SO", enomoto_solver.__file__, flush=True)
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),1e-4,None,1); t=time.perf_counter()-t
print("RES "+json.dumps(dict(status=q["status"],objective=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=t)),flush=True)'''
done = {(r["p"], r["q"], r["s"], r["arm"]) for r in map(json.loads, open(O))} if O.exists() else set(); L = threading.Lock()
def one(u):
    p, q, s, a = u
    if u in done: return
    mps = M / f".miplib_cache/perm/{p}__q{q}.mps" if q else Path(rb.fetch(p, M / ".miplib_cache"))
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONUNBUFFERED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_DEBUG_PRETIME="1", ENOMOTO_MIP_POLISH_STATS="v", PYTHONPATH=str(SRC / "python"))
    if q: env["ENOMOTO_MIP_REORDER"] = "0"
    if a != "off": env["ENOMOTO_MIP_COMPSPLIT_REBASIS"] = a
    t0 = time.time(); P = subprocess.Popen([sys.executable, "-c", OURS, str(mps), str(TL)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
    k = threading.Timer(TL + 300, P.kill); k.start(); X = [f"[{time.time() - t0:8.2f}] {l}" for l in P.stdout]; P.wait(); k.cancel()
    with gzip.open(D / f"logs/{p}__q{q}_s{s}_{a}.log.gz", "wt") as f: f.write("".join(X))
    R = [l.split("RES ", 1)[1] for l in X if "] RES " in l]; r = json.loads(R[-1]) if R else dict(status="crash", time=time.time() - t0)
    r = dict(p=p, q=q, s=s, arm=a, par=PAR, tl=TL, **r, at=time.strftime("%m-%d %H:%M:%S"))
    with L: open(O, "a").write(json.dumps(r) + "\n"); print(r["at"], p, f"q{q} s{s}", a, r["status"], round(r["time"], 1), r.get("objective"), r.get("nodes"), flush=True)
U = [(p, q, s) for s in I("seed", "1") for q in I("q", "0,2,3") for p in opt.get("p", "snp-02-004-104").split(",")]
with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, [(*u, ARMS[(i + j) % len(ARMS)]) for i, u in enumerate(U) for j in range(len(ARMS))]))
print("### 済み")
