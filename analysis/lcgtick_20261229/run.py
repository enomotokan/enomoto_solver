"""LCGTK_DIAG=2 で LCG の 1 回ごとの実時間と生の数を取る (1T・種 1・60 秒・3 本並列): python run.py 問題,... [札=値;...] [腕] → res/<腕>/<問題>.gz (続きから)"""
import gzip, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
SRC = os.environ.get("SRC", "/home/user/es_slow"); AV = dict(x.split("=", 1) for x in (sys.argv[2] if len(sys.argv) > 2 else "").split(";") if x); an = sys.argv[3] if len(sys.argv) > 3 else "def"
O = D / "res" / an; O.mkdir(parents=True, exist_ok=True); MARK = M / ".git/measuring"
if MARK.exists(): sys.exit("ほかの計測中")
C = '''import sys,time,json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m,_,_,_=bh._read_our_model(Path(sys.argv[1])); t=time.perf_counter(); q=m.solve(None,False,float(sys.argv[2]),1e-4,None,1)
print("RES",json.dumps(dict(status=q["status"],objective=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=time.perf_counter()-t)),flush=True)'''
def one(p):
    f = O / f"{p}.gz"
    if f.exists(): return
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_LCGTK_DIAG="2", PYTHONPATH=SRC + "/python") | AV
    try: mps = "/home/user/enomoto_solver/.miplib_cache/perm/neos-1122047__q2.mps" if p == "neos-1122047__q2" else rb.fetch(p, M / ".miplib_cache")
    except Exception as e: print(p, "入力なし", repr(e)[:80], flush=True); return
    try: o = subprocess.run([sys.executable, "-c", C, str(mps), "60"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=240).stdout
    except subprocess.TimeoutExpired as e: o = (e.stdout or b"").decode(errors="replace")
    L = [l for l in o.splitlines() if l.startswith(("LCGTK", "MIP: LCGBANK: q", "MIP: ROOTLCG:", "TRSTAT: tree start", "RES ", "MIP: restart "))]
    gzip.open(f, "wt").write("\n".join(L) + "\n"); print(p, L[-1][:120] if L else "なし", flush=True)
MARK.write_text(f"pid {os.getpid()}\nwhat lcgtick\n")
try:
    with ThreadPoolExecutor(3) as ex: list(ex.map(one, sys.argv[1].split(",")))
finally: MARK.unlink(missing_ok=True)
print("### 済み")
