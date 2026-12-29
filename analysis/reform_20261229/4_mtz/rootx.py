"""当方の根のカットの後の点 (診断 ENOMOTO_MIP_DEBUG_DUMP_ROOT_X) を (ア)(イ)(ウ) が破るか: python rootx.py 並列 上限秒 出力.jsonl 問題 ...  (1T・種 1)"""
import subprocess, sys, json, os, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = D + "/../../.."; C = R + "/.miplib_cache/"; X = C + "rootx/"; os.makedirs(X, exist_ok=True)
if sys.argv[1] == "chk":
    sys.path.insert(0, D); from mtz import *
    f = sys.argv[2]; a = arrays(load(f + "0.mps")); arcs, cl, of = detect(a); S = Sep(a, arcs, cl, of); r = dict(arcs=len(arcs), cyc=len(S.arcs))
    for k in ("x0", "x"):
        x = np.loadtxt(f + "0_" + k + ".txt", ndmin=1); r["obj_" + k] = float(a["c"] @ x)
        L = S.viol(S.lifted(S.vals(x)), x); C2 = S.sec(x, True) if S.arcs else []
        r["lift_" + k] = len(L); r["liftv_" + k] = round(L[0][2], 4) if L else 0
        for ty in ("sec", "cap"): V = [c[2] for c in C2 if c[3] == ty]; r[f"{ty}_{k}"] = len(V); r[f"{ty}v_{k}"] = round(max(V, default=0), 4)
    print(json.dumps(r)); sys.exit()
par, tl, out = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
def one(p):
    f = X + p + "_"; t0 = time.time(); r = dict(p=p); w = None
    if not os.path.exists(f + "0_x0.txt"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=R + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_DUMP_ROOT_X=f)
        w = subprocess.Popen([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", C + p + ".mps", str(tl), "1", "1e-4"], env=env, stdout=open(f + "out", "w"), stderr=open(f + "err", "w"))
        while w.poll() is None and "root LP solution written" not in open(f + "err").read(): time.sleep(0.3)
        if w.poll() is None: w.kill()
        w.wait()
    r["t"] = round(time.time() - t0, 1)
    if not os.path.exists(f + "0_x0.txt"): r["none"] = open(f + "out").read()[:200] or "no dump"
    else:
        q = subprocess.run([sys.executable, __file__, "chk", f], capture_output=True, text=True); r.update(json.loads(q.stdout) if q.stdout else dict(err=q.stderr[-300:]))
    open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
if sys.argv[1:2] and __name__ == "__main__" and par: 
    with ThreadPoolExecutor(par) as ex: list(ex.map(one, sys.argv[4:]))
