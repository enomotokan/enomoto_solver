"""LP を版ごとに解き、状態・目的値・元の行と境界の破れ・秒を記録する (守りの副作用の確かめ)。
python3 run.py <作業表.json> <出力.jsonl> <同時に走らせる本数> <版の置き場.json>
作業表: [[組, 問題, MPS のパス, 整数の印を外すか], …] と条件 {"th":…, "solver":…, "tl":…} を {"jobs":…, "arms":[[版, th, solver, 札の辞書]…], "tl":…} で書く。
同じ問題の腕は同時に走らせ (本数の分だけ)、版どうしの条件をそろえる。版 "highs" は HiGHS。続きから回る。"""
import json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SCR = os.environ.get("LPG_TMP", tempfile.gettempdir())

def relax(src, dst):
    """整数の印を外す: MARKER の行を捨て、BV・LI・UI の境界を連続の形に直す"""
    sec = ""
    with open(src, encoding="latin-1") as f, open(dst, "w", encoding="latin-1") as g:
        for l in f:
            if l[:1] not in " \t\n*": sec = l.split()[0]
            elif sec == "COLUMNS" and "'MARKER'" in l: continue
            elif sec == "BOUNDS":
                t = l.split()
                if t and t[0] == "BV": l = " UP " + " ".join(t[1:3]) + " 1\n"
                elif t and t[0] in ("LI", "UI"): l = " " + {"LI": "LO", "UI": "UP"}[t[0]] + " " + " ".join(t[1:]) + "\n"
            g.write(l)

def check(mps, x):
    """HiGHS の読み込みで、点の破れを守りの式 (src/simplex/lpcheck.rs の row_violation) と生の量の両方で測る"""
    import highspy, numpy as np
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("small_matrix_value", 1e-12); h.readModel(mps); lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_; x = np.asarray(x, float); assert len(x) == n, (len(x), n)
    A = lp.a_matrix_; st, ix, v = np.asarray(A.start_), np.asarray(A.index_), np.asarray(A.value_, float)
    if A.format_ == highspy.MatrixFormat.kRowwise: row, col = np.repeat(np.arange(m), np.diff(st)), ix
    else: col, row = np.repeat(np.arange(n), np.diff(st)), ix
    lb, ub, lo, up, c = (np.asarray(a, float) for a in (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_, lp.col_cost_))
    bv = np.maximum(np.maximum(lb - x, x - ub), 0.0); big = np.ones(m); np.maximum.at(big, row, abs(v)); sabs = np.bincount(row, abs(v * x[col]), m)
    r = {"obj": float(c @ x + lp.offset_), "bnd": float(bv.max(initial=0)), "bnd_rel": float((bv / np.maximum(1, np.where(x < lb, abs(lb), abs(ub)))).max(initial=0)) if n else 0.0}
    worst = None
    for tag, y in (("x", x), ("clip", np.minimum(np.maximum(x, lb), ub))):
        a = np.bincount(row, v * y[col], m); d = np.maximum(np.maximum(lo - a, a - up), 0.0); rhs = np.where(a < lo, lo, up); rhs = np.where(np.isfinite(rhs), rhs, 0.0)
        g = (d - 4 * 2.220446049250313e-16 * (sabs + abs(rhs))) / big
        if m:
            i = int(g.argmax()); k = int(d.argmax())
            w = {"g": float(g[i]), "viol": float(d[i]), "big": float(big[i]), "rhs": float(abs(rhs[i])), "sabs": float(sabs[i]), "row": i, "tag": tag}
            r["row_" + tag] = float(d[k]); r["row_rel_" + tag] = float((d / np.maximum(1, abs(rhs))).max())
            if worst is None or w["g"] > worst["g"]: worst = w
    r["guard"] = worst; r["dualname"] = None
    return r

if sys.argv[1] == "--one":
    mps, arm, th, solver, tl = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], float(sys.argv[6])
    if arm == "highs":
        import highspy
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", tl); h.setOptionValue("threads", th); h.setOptionValue("small_matrix_value", 1e-12); h.readModel(mps)
        t = time.perf_counter(); h.run(); t = time.perf_counter() - t; s = h.modelStatusToString(h.getModelStatus()); i = h.getInfo()
        print("RES" + json.dumps({"status": s, "obj": i.objective_function_value if s == "Optimal" else None, "t": round(t, 3), "pinf": i.max_primal_infeasibility, "dinf": i.max_dual_infeasibility})); sys.exit()
    from enomoto_solver import _core
    m = _core.PyModel(); m.read_mps(open(mps, encoding="latin-1").read())
    t = time.perf_counter(); r = m.solve(lp_solver=None if solver == "auto" else solver, distinguish_infeasible_unbounded=True, time_limit=tl, threads=th, log=False); t = time.perf_counter() - t
    o = {"status": r["status"], "obj": r["objective"], "t": round(t, 3)}
    if r["x"] is not None:
        import hashlib
        o["xh"] = hashlib.md5(repr(r["x"]).encode()).hexdigest()[:12]; o["chk"] = check(mps, r["x"])
    print("RES" + json.dumps(o)); sys.exit()

if __name__ == "__main__":
    W, out, N, V = json.load(open(sys.argv[1])), sys.argv[2], int(sys.argv[3]), json.load(open(sys.argv[4]))
    key = lambda r: (r["set"], r["p"], r["arm"], r["th"], r["solver"], json.dumps(r["env"], sort_keys=True))
    done = {key(json.loads(l)) for l in open(out)} if os.path.exists(out) else set(); tl = W["tl"]
    stop = time.time() + float(os.environ.get("LPG_MIN", "1e9")) * 60; left = 0
    def one(j, f, a):
        s, p, _, _ = j; arm, th, solver, env = a
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", ENOMOTO_DEBUG_LPCHECK="1", **env)
        if arm != "highs": e["PYTHONPATH"] = V[arm]
        t = time.time(); r = {"set": s, "p": p, "arm": arm, "th": th, "solver": solver, "env": env, "tl": tl}
        try:
            q = subprocess.run([sys.executable, "-W", "ignore", __file__, "--one", f, arm, str(th), solver, str(tl)], env=e, capture_output=True, text=True, timeout=tl * 3 + 300)
            o = [json.loads(l[3:]) for l in q.stdout.splitlines() if l.startswith("RES")]; r.update(o[-1] if o else {"status": "crash", "rc": q.returncode, "err": q.stderr[-400:]})
            g = [l for l in q.stderr.splitlines() if l.startswith("LPCHECK")]
            if g: r["lpcheck"] = g[:6]
        except subprocess.TimeoutExpired: r["status"] = "killed"
        r["wall"] = round(time.time() - t, 1); r["at"] = time.strftime("%m-%d %H:%M:%S")
        with open(out, "a") as g: g.write(json.dumps(r, ensure_ascii=False) + "\n")
    for i, j in enumerate(W["jobs"]):
        A = [a for a in W["arms"] if (j[0], j[1], a[0], a[1], a[2], json.dumps(a[3], sort_keys=True)) not in done]
        if not A: continue
        if time.time() > stop: left += 1; continue
        with tempfile.TemporaryDirectory(dir=SCR) as d:
            f = str(ROOT / j[2])
            if j[3]: relax(f, d + "/a.mps"); f = d + "/a.mps"
            A = A[i % len(A):] + A[:i % len(A)]
            with ThreadPoolExecutor(N) as ex: list(ex.map(lambda a: one(j, f, a), A))
    print("ALLDONE" if not left else f"残り {left} 問")
