"""python run.py <TH> <並列> <並び,..> <腕=札:値;..  腕..> [--p=問題,..] [--tl=60] → res.jsonl・logs/ (続きから)。並び x1 = 元、qN = permute_mps の種 N (REORDER=0)"""
import atexit, gzip, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[2]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
A = [x for x in sys.argv[1:] if not x.startswith("--")]; opt = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--")); TH, PAR, QS = int(A[0]), int(A[1]), A[2].split(",")
ARMS = [(a.partition("=")[0], dict(v.split(":") for v in a.partition("=")[2].split(";") if v)) for a in A[3:]]; TL = int(opt.get("tl", 60)); SRC = opt.get("src", "/home/user/es_rl/python")
EX = ["neos-1122047", "neos-911970", "neos-960392", "thor50dday", "mushroom-best", "neos-873061", "mzzv42z", "uccase12"]; P58 = json.loads((M / "analysis/lcggain_20261208/p58.json").read_text()); P = opt["p"].split(",") if "p" in opt else P58 + [p for p in EX if p not in P58]
MARK = M / ".git/measuring"
if MARK.exists(): sys.exit("ほかの計測中")
from check_flags import check
if bad := check(SRC, {k for _, v in ARMS for k in v if k != 'PYTHONPATH'})[0]: sys.exit(f"ない札: {bad}")
MARK.write_text(f"pid {os.getpid()}\nwhat slowsolved proto\n"); atexit.register(lambda: MARK.unlink(missing_ok=True)); (D / "logs").mkdir(exist_ok=True); O = D / "res.jsonl"; L = threading.Lock(); PD = M / ".miplib_cache/perm"; PD.mkdir(exist_ok=True)
done = {(r["p"], r["q"], r["th"], r["arm"], r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set()
C = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),1e-4,None,int(sys.argv[3]))
print("RES "+json.dumps(dict(status=q["status"],obj=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=time.perf_counter()-t,first=q.get("first_solution_time"))),flush=True)'''
FL = threading.Lock()
def unit(u):
    i, q, p = u; todo = [a for a in ARMS if (p, q, TH, a[0], TL) not in done]
    if not todo: return
    try:
        with FL:
            mps = Path(rb.fetch(p, M / ".miplib_cache"))
            if q != "x1":
                s, mps = mps, PD / f"{p}__{q}.mps"
                if not mps.exists(): subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(s), str(mps), q[1:]], check=True)
    except Exception as e: print("入力なし", p, repr(e)[:100], flush=True); return
    for an, av in todo[i % len(todo):] + todo[:i % len(todo)]:
        env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=SRC) | av | ({} if q == "x1" else {"ENOMOTO_MIP_REORDER": "0"}); t = time.time()
        try: out = subprocess.run([sys.executable, "-c", C, str(mps), str(TL), str(TH)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=TL + 300).stdout
        except subprocess.TimeoutExpired as e: out = (e.stdout or b"").decode(errors="replace")
        gzip.open(D / f"logs/{p}__{q}_{TH}t_{an}.log.gz", "wt").write(out)
        R = [l for l in out.splitlines() if l.startswith("RES ")]; r = json.loads(R[-1][4:]) if R else dict(status="crash", time=time.time() - t)
        r = dict(p=p, q=q, th=TH, arm=an, tl=TL, **r)
        with L: open(O, "a").write(json.dumps(r) + "\n"); print(p, q, TH, an, r["status"], round(r["time"], 1), r.get("obj"), r.get("nodes"), flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(unit, [(i + j, q, p) for j, q in enumerate(QS) for i, p in enumerate(P)]))
print("### 済み", TH, QS)
