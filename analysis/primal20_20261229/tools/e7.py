"""E7: 独立な走の解との掛け合わせ。e7.py run (4T 300 秒 × 9 問 × 種 21〜24、暫定解を全部書き出す) | e7.py dist (走の中と走の間の距離・倍率) | e7.py sub [best|worst] (部分問題を解く) | e7.py tab"""
import collections, glob, json, math, os, subprocess, sys, time
import numpy as np
R = "/home/user/p20"; E = R + "/e7"; W = "/home/user/enomoto_solver/analysis/verdiff_20261231/tools/w.py"; os.makedirs(E, exist_ok=True); PY = "/home/user/venv_h/bin/python"
P0 = ["50v-10", "leo2", "nexp-150-20-8-5", "brazil3", "neos-3216931-puriri", "sing326", "proteindesign122trx11p8"]; P1 = ["neos-4647030-tutaki", "proteindesign121hz512p9"]; PS = P0 + P1; SD = (21, 22, 23, 24)
def sols(p, s): return sorted(((float(b[1]), float("_".join(b[2:])[:-4]), f) for f in glob.glob(f"{E}/{p}_{s}/*.bin") for b in [os.path.basename(f).split("_")]), key=lambda t: (t[1], t[0]))  # (秒, 値, 名前)、値の良い順 (最小化)
rd = lambda f: np.fromfile(f)  # noqa: E731
def info(p):
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/mps/{p}.mps.gz"); lp = h.getLp()
    I = np.array([t != highspy.HighsVarType.kContinuous for t in lp.integrality_]) & (np.array(lp.col_upper_) > np.array(lp.col_lower_)); c = np.array(lp.col_cost_); xs = np.loadtxt(f"{R}/sol/{p}.x"); return np.flatnonzero(I), xs, float(c @ xs + lp.offset_), np.load(f"{R}/lp/{p}.npz")["x"]
def pick(p):  # 走ごとの終わりの解を値の順に
    return sorted(((sols(p, s)[0], s) for s in SD if sols(p, s)), key=lambda t: (t[0][1], t[1]))
def stop():
    if os.path.exists(R + "/STOP7"): sys.exit("止めた")
M = "/home/user/enomoto_solver/.git/measuring"
if sys.argv[1] in ("run", "sub"): open(M, "w").write(f"pid {os.getpid()}\nwhat primal20 E7\n"); import atexit; atexit.register(lambda: os.path.exists(M) and os.unlink(M))
if sys.argv[1] == "run":
    for s in SD:
        for p in PS:
            d = f"{E}/{p}_{s}"
            if os.path.exists(d + "/ok"): continue
            stop(); os.makedirs(d, exist_ok=True); [os.unlink(f) for f in glob.glob(d + "/*")]
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_REORDER="0", ENOMOTO_DEBUG_E7DUMP=d)
            o = subprocess.run([sys.executable, W, R + "/e7src", f"{R}/mps/{p}.mps.gz", "300", "4"], env=e, cwd="/", capture_output=True, text=True).stdout.strip().splitlines()[-1:]
            open(d + "/ok", "w").write("".join(o)); print(p, s, *o, len(glob.glob(d + "/*.bin")), flush=True)
elif sys.argv[1] == "dist":
    for p in PS:
        ii, xs, zs, z = info(p); K = pick(p); n = len(ii)
        if len(K) < 2: print(p, "解のある走が 2 未満"); continue
        X = {s: rd(t[2])[ii] for t, s in K}; xs = xs[ii]; z = z[ii]; D = lambda a, b: np.abs(a - b) > .5  # noqa: E731
        print(f"\n{p} 整数列 {n} 最適 {zs:.10g} 走の終わり", [(s, t[1], round(t[0]), len(sols(p, s))) for t, s in K])
        between = [int(D(X[a], X[b]).sum()) for i, a in enumerate(X) for b in list(X)[i + 1:]]; within, lift_w, lift_b, cov = [], [], [], []
        for (t, s) in K:
            x = X[s]; e = D(x, xs); S = [rd(f[2])[ii] for f in sols(p, s)[1:]]; S = [y for y in S if D(x, y).any()][:2]; within += [int(D(x, y).sum()) for y in S]
            def lift(ys, d=.1):  # 食い違いを先に外し、足りない分は無作為 (期待値)
                u = np.zeros(n, bool)
                for y in ys: u |= D(x, y)
                k = int(u.sum()); q = math.ceil(d * n); h = int((u & e).sum()); r = int(e.sum()); return (h * min(1, q / max(k, 1)) + (r - h) * max(0, q - k) / max(n - k, 1)) / max(r, 1) / d, h / max(r, 1)
            o = [X[b[1]] for b in K if b[1] != s][:2]; bl = e & ~(np.abs(z - x) > 1e-6)
            lift_w.append(lift(S)); lift_b.append(lift(o)); cov.append((int(e.sum()), int(bl.sum())))
        print(f"  違う列 (走の間) {between}  (走の中、終わりの解と次に良い 2 解) {within}  最適との違い・うち盲点 {cov}")
        print("  倍率 (1 割外す)・拾える割合: 走の中", [f"{a:.1f}/{b:.0%}" for a, b in lift_w], "走の間", [f"{a:.1f}/{b:.0%}" for a, b in lift_b])
        for T in (15, 30, 60, 120, 300):  # 早い時点の解でも独立か
            Y = {}
            for s in SD:
                v = [t for t in sols(p, s) if t[0] <= T]
                if v: Y[s] = rd(v[0][2])[ii]
            b = [int(D(Y[a], Y[c]).sum()) for i, a in enumerate(Y) for c in list(Y)[i + 1:]]; print(f"  {T} 秒までの解: 解のある走 {len(Y)}、走の間の違い {b}", end="")
            (t0, s0) = K[0]; x = X[s0]; e = D(x, xs); u = np.zeros(n, bool)
            for s in [q for q in Y if q != s0][:2]: u |= D(x, Y[s])
            print(f"、一番良い解の誤りのうち拾える割合 {(u & e).sum() / max(e.sum(), 1):.0%} (外す列 {u.sum() / n:.1%})")
elif sys.argv[1] == "sub":
    wh = sys.argv[2] if len(sys.argv) > 2 else "best"
    done = {tuple(json.loads(l)[k] for k in ("p", "wh", "arm", "f", "seed")) for l in open(E + "/sub.jsonl") if '"err"' not in l} if os.path.exists(E + "/sub.jsonl") else set()
    for sd in ((1, 2) if wh == "big" else (1, 2, 3)):
        for p in PS:
            K = pick(p)
            if len(K) < 3: continue
            (t, s) = K[-1] if wh == "worst" else K[0]; x = rd(t[2]); ii = info(p)[0]; f = lambda y, nm: (np.savetxt(f"{E}/{p}_{wh}_{nm}.x", y, fmt="%.17g"), f"{E}/{p}_{wh}_{nm}.x")[1]  # noqa: E731
            pool = [y for y in (rd(q[2]) for q in sols(p, s)[1:]) if (np.abs(y - x)[ii] > .5).any()][:2]; oth = [y for y in (rd(q[0][2]) for q in K if q[1] != s) if (np.abs(y - x)[ii] > .5).any()][:2]
            ref = f(x, "ref"); A = {"rins": "rinsd"}
            if pool: A["within"] = "cross:" + ",".join(f(y, f"w{i}") for i, y in enumerate(pool))
            if oth: A["indep"] = "cross:" + ",".join(f(y, f"o{i}") for i, y in enumerate(oth))
            for fr in ((0.5, 0.3) if wh == "big" else (0.9, 0.7)):
                a = list(A.items()); a = a[(sd - 1) % len(a):] + a[: (sd - 1) % len(a)]
                for arm, nb in a:
                    if (p, wh, arm, fr, sd) in done: continue
                    stop(); o = subprocess.run([PY, R + "/sub7.py", p, nb, str(fr), str(sd), "60", ref], env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_TRACE_INC": "1"}, capture_output=True, text=True); l = [q for q in o.stdout.splitlines() if q.startswith("{")]
                    r = json.loads(l[-1]) if l else dict(p=p, f=fr, seed=sd, err=o.stderr[-300:]); r.update(wh=wh, arm=arm); open(E + "/sub.jsonl", "a").write(json.dumps(r) + "\n"); print(p, arm, fr, sd, r.get("refobj"), "->", r.get("obj"), r.get("status"), r.get("t"), r.get("err", "")[-120:], flush=True)
elif sys.argv[1] == "tab":
    G = collections.defaultdict(dict)
    for l in open(E + "/sub.jsonl"):
        r = json.loads(l)
        if "err" not in r: G[r["wh"], r["p"]].setdefault(r["arm"], []).append(max(0.0, (r["refobj"] - r["obj"]) / max(1, abs(r["refobj"]))) if r["obj"] is not None else 0.0)
    c = collections.Counter()
    for (wh, p), a in G.items():
        s = {k: (sum(x > 1e-9 for x in v) / len(v), sum(v) / len(v), len(v)) for k, v in a.items()}; j = ""
        if len(s) == 3:
            i = s["indep"]; o = [s["rins"], s["within"]]; j = "勝ち" if all(i[0] > q[0] and i[1] > q[1] for q in o) else "負け" if any(i[0] < q[0] and i[1] < q[1] for q in o) else "割れた"; c[wh, "元" if p in P0 else "足した", j] += 1
        print(wh, p, {k: f"{v[0]:.2f} / {v[1]:.2e} ({v[2]})" for k, v in sorted(s.items())}, j)
    print(dict(c))
