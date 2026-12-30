"""P58 のうち切り上げが働く組を数える (秒は比べない): python3 scan.py スレッド 並べる本数 上限の秒 [問題ファイル] [出力] [並び,並び] → scan.jsonl。働いた時点で自分の走を止める。並び q0・q1・q2、種 1。"""
import gzip, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[2]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
TH, PAR, TL = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]); A = sys.argv[4:]; O = D / (A[1] if len(A) > 1 else "scan.jsonl"); PF = D / A[0] if A else D.parent / "preround/p58.txt"; QS = [int(x) for x in A[2].split(",")] if len(A) > 2 else [0, 1, 2]; PD = M / ".miplib_cache/perm"; L = threading.Lock()
RUN = "import sys; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; m = bh._read_our_model(Path(sys.argv[1]))[0]; r = m.solve(None, False, float(sys.argv[2]), 1e-4, None, int(sys.argv[3])); print('RES', r['status'], flush=True)"
done = {(r["p"], r["q"], r["th"]) for r in map(json.loads, open(O))} if O.exists() else set()
def one(u):
    q, p = u
    if (p, q, TH) in done: return
    try: mps = Path(rb.fetch(p, M / ".miplib_cache"))
    except Exception as e:
        with L: print("取得に失敗", p, repr(e)[:150], flush=True)
        return
    if q:
        s, mps = mps, PD / f"{p}__q{q}.mps"
        if not mps.exists(): subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(s), str(mps), str(q)], check=True)
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH="/home/user/es_lc", ENOMOTO_MIP_LOOPCUT="1")
    if q: env["ENOMOTO_MIP_REORDER"] = "0"
    t = time.time(); c = subprocess.Popen([sys.executable, "-c", RUN, str(mps), str(TL), str(TH)], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    k = threading.Timer(TL + 60, c.kill); k.start(); hit, st = None, "crash"
    for l in c.stdout:
        if "-> leave the loop true" in l: hit = l.strip()[:260]
        if hit and "RSTPREV LOOPCUT" not in l and "leave the loop true" not in l:
            if "cut loop done" in l: st = "hit"; c.kill(); break
        if l.startswith("RES "): st = l.split()[1]
    c.wait(); k.cancel(); r = dict(p=p, q=q, th=TH, st=st, hit=hit if st == "hit" else None, near=hit, t=round(time.time() - t, 1))
    with L: open(O, "a").write(json.dumps(r) + "\n")
    if hit: print(p, f"q{q} {TH}T", st, r["t"], hit[:200], flush=True)
with ThreadPoolExecutor(PAR) as ex: list(ex.map(one, [(q, p) for q in QS for p in PF.read_text().split()]))
R = [json.loads(l) for l in open(O)]; R = [r for r in R if r["th"] == TH]; print("### 済み", TH, len(R), "働いた", sum(r["st"] == "hit" for r in R), "crash", [(r["p"], r["q"]) for r in R if r["st"] == "crash"], flush=True)
