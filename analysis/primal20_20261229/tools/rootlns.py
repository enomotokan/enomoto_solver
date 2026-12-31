"""根の間の大近傍探索のまね: rootlns.py run (rail01 の 4T の走) | sim | tab | one 問題 近傍 外す割合 種 秒 始めの.npy 出力.npy"""
import glob, json, os, subprocess, sys, tempfile, time
import numpy as np
R = "/home/user/p20"; E = R + "/e7"; O = R + "/rl"; PY = sys.executable; os.makedirs(O, exist_ok=True)
W = "/home/user/enomoto_solver/analysis/verdiff_20261231/tools/w.py"; M = "/home/user/enomoto_solver/.git/measuring"
T = {"neos-3216931-puriri": (7, 150), "sing326": (16, 190), "rail01": (36, 250)}; SD = (21, 22, 23, 24)
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0["OPENBLAS_NUM_THREADS"] = "1"
def sols(p, s): return sorted((float(b[1]), float("_".join(b[2:])[:-4]), f) for f in glob.glob(f"{E}/{p}_{s}/*.bin") for b in [os.path.basename(f).split("_")])
def stop():
    if os.path.exists(R + "/STOP7"): sys.exit("止めた")
cmd = sys.argv[1]
if cmd in ("run", "sim"):
    open(M, "w").write(f"pid {os.getpid()}\nwhat primal20 rootlns\n"); import atexit; atexit.register(lambda: os.path.exists(M) and os.unlink(M))
if cmd == "run":
    for s in SD:
        d = f"{E}/rail01_{s}"
        if os.path.exists(d + "/ok"): continue
        stop(); os.makedirs(d, exist_ok=True); [os.unlink(f) for f in glob.glob(d + "/*")]
        o = subprocess.run([PY, W, R + "/e7src", f"{R}/mps/rail01.mps.gz", "300", "4"], env=dict(env0, ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_REORDER="0", ENOMOTO_DEBUG_E7DUMP=d), cwd="/", capture_output=True, text=True).stdout.strip().splitlines()[-1:]
        open(d + "/ok", "w").write("".join(o)); print("rail01", s, *o, flush=True)
elif cmd == "one":
    p, nb, d, seed, tl, xf, out = sys.argv[2:]; src = open(R + "/sub7.py").read()  # 部分問題の作り方は sub7.py と同じものを使い、解だけ取り出す
    x0 = np.load(xf); t = tempfile.mkdtemp(dir=R + "/tmp"); np.savetxt(t + "/ref.x", x0, fmt="%.17g")
    sys.argv = ["sub7", p, nb, repr(1 - float(d)), seed, tl, t + "/ref.x"]; src = src.replace("/subres.jsonl", "/rl/subres.jsonl"); exec(compile(src, "sub7", "exec"))
    v = next((r[q] for q in ("x", "solution", "values", "primal") if q in r and r[q] is not None), None)
    if o["obj"] is not None and v is not None: y = x0.copy(); y[k] = np.asarray(v); np.save(out, y)
elif cmd == "sim":
    for s in SD:
        for p, (a, b) in T.items():
            f = f"{O}/{p}_{s}.json"
            if os.path.exists(f): continue
            S = sols(p, s)
            if not S or S[0][0] >= b: json.dump(dict(p=p, s=s, log=[], none=True), open(f, "w")); continue
            now = max(a, S[0][0]); x = None; z = np.inf; ds = dict(rinsd=.5, rand=.5, graph=.5); L = []; i = 0
            while now < b - 1:
                stop(); v = min((q for q in S if q[0] <= now), key=lambda q: q[1])
                if v[1] < z - 1e-9 * max(1, abs(z) if np.isfinite(z) else 1): z = v[1]; x = np.fromfile(v[2])
                nb = ("rinsd", "rand", "graph")[i % 3]; i += 1; xf, of = O + "/cur.npy", O + "/new.npy"; np.save(xf, x); os.path.exists(of) and os.unlink(of)
                r = subprocess.run([PY, __file__, "one", p, nb, repr(ds[nb]), str(s * 1000 + i), repr(min(30, b - now)), xf, of], env=env0, cwd="/", capture_output=True, text=True)
                try: o = json.loads(r.stdout.strip().splitlines()[-1])
                except Exception: sys.exit(f"落ちた {p} {s} {nb}: {r.stderr[-1500:]}")
                now += max(o["t"], .1); imp = os.path.exists(of) and o["obj"] < z; L.append([round(now, 1), nb, round(ds[nb], 3), o["status"], o["t"], z, o["obj"], bool(imp)])
                if imp: x = np.load(of); z = o["obj"]
                ds[nb] = min(.95, ds[nb] * 1.2) if o["status"] in ("infeasible", "optimal") else ds[nb] * .8
            e = min((q[1] for q in S if q[0] <= b)); json.dump(dict(p=p, s=s, log=L, z=z, run_b=e, run_end=min(q[1] for q in S)), open(f, "w")); print(p, s, len(L), sum(l[-1] for l in L), "まね", z, "元の走 終わりの時刻", e, "300 秒", min(q[1] for q in S), flush=True)
else:
    for p in T:
        for s in SD:
            if os.path.exists(f"{O}/{p}_{s}.json"):
                q = json.load(open(f"{O}/{p}_{s}.json")); L = q["log"]; print(p, s, "回数", len(L), {n: (sum(l[1] == n for l in L), sum(l[1] == n and l[-1] for l in L)) for n in ("rinsd", "rand", "graph")}, "まね", q.get("z"), "根の終わり", q.get("run_b"), "300 秒", q.get("run_end"), "当たり" if q.get("z", 1e99) < q.get("run_end", 1e99) - 1e-6 * abs(q.get("run_end", 1)) else "-")
