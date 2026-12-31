"""E6 の台本: e6.py run (4T 600 秒の出発の解) | bd (bdh.py を回す) | tab"""
import glob, json, os, subprocess, sys
import numpy as np
R = "/home/user/p20"; O = R + "/e6"; os.makedirs(O, exist_ok=True); PY = sys.executable; M = "/home/user/enomoto_solver/.git/measuring"; W = "/home/user/enomoto_solver/analysis/verdiff_20261231/tools/w.py"
P = ["50v-10", "sing326", "supportcase12", "neos-848589", "buildingenergy", "rmatr200-p5", "istanbul-no-cutoff"]; MULTI = {"supportcase12", "sing326", "rmatr200-p5", "istanbul-no-cutoff"}
mps = lambda p: next(f for d in (R + "/mps", R + "/mu", R + "/dl_ist", "/home/user/bench_mps", "/home/user/mps", R + "/m58raw") for f in (f"{d}/{p}.mps.gz", f"{d}/{p}.mps") if os.path.exists(f))  # noqa: E731
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env["OPENBLAS_NUM_THREADS"] = "1"
def stop():
    if os.path.exists(R + "/STOP7"): sys.exit("止めた")
if sys.argv[1] != "tab": open(M, "w").write(f"pid {os.getpid()}\nwhat primal20 E6\n"); import atexit; atexit.register(lambda: os.path.exists(M) and os.unlink(M))
if sys.argv[1] == "run":
    for p in P:
        d = f"{O}/{p}"
        if os.path.exists(d + "/ok"): continue
        stop(); os.makedirs(d, exist_ok=True); [os.unlink(f) for f in glob.glob(d + "/*")]
        o = "".join(subprocess.run([PY, W, R + "/e7src", mps(p), "600", "4"], env=dict(env, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_DEBUG_E7DUMP=d), cwd="/", capture_output=True, text=True).stdout.strip().splitlines()[-1:])
        S = sorted((float("_".join(os.path.basename(f).split("_")[2:])[:-4]), f) for f in glob.glob(d + "/*.bin"))
        if S: np.savetxt(d + ".x", np.fromfile(S[0][1]), fmt="%.17g")
        open(d + "/ok", "w").write(o); print(p, o, S[0][0] if S else None, flush=True)
elif sys.argv[1] == "bd":
    done = {(q["p"], q["arm"]) for q in map(json.loads, open(O + "/res.jsonl"))} if os.path.exists(O + "/res.jsonl") else set()
    for how, st in (("prox", 1), ("prox", 0), ("dual", 1), ("dual", 0), ("why", 0)):
        for p in P:
            arm = how + ("_x" if st else "_0")
            if (p, arm) in done or (how == "why" and p not in MULTI and p not in ("neos-848589", "buildingenergy", "50v-10")) or (st and not os.path.exists(f"{O}/{p}.x")): continue
            stop()
            try: r = subprocess.run([PY, "/home/user/enomoto_solver/analysis/primal20_20261229/tools/bdh.py", mps(p), how, "60"] + ([f"{O}/{p}.x"] if st else []), env=env, capture_output=True, text=True, timeout=900, cwd="/"); L = r.stdout.strip().splitlines(); q = json.loads(L[-1]) if L else dict(err=r.stderr[-600:])
            except subprocess.TimeoutExpired: q = dict(err="壁 900 秒")
            q.update(p=p, arm=arm); open(O + "/res.jsonl", "a").write(json.dumps(q) + "\n"); print(p, arm, json.dumps({k: v for k, v in q.items() if k != "trace"})[:600], flush=True)
