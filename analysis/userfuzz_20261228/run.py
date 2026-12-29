"""解く: python3 run.py 腕 スレッド 並べ替え 始め 数 出力.jsonl [並列 4]。腕の置き場と環境変数は ARMS。highs の腕は highspy 1.16.1。
200 種ごとに別のプロセス。落ちた種は st=crash として次へ進む。行: s 種、st 状態、o 目的値、x 解、t 秒"""
import json, os, subprocess, sys, time
S = os.environ.get("UF_DIR", "/tmp/claude-0/s/531903760888/scratchpad")
ARMS = {"r038": ("py_u38", {}), "tip1": ("py_utip", {"ENOMOTO_T_COEF_TIGHTEN_EXACT": "1"}), "tip": ("py_utip", {}), "r039": ("py_u39", {}), "r039n": ("py_u39n", {}), "pc0": ("py_main", {}), "pc1": ("py_main", {"ENOMOTO_MIP_PRUNECHK": "1"}), "fix": ("py_ufix", {}), "fix2": ("py_ufix2", {}), "rcab": ("py_rcab", {}), "bonly": ("py_bonly", {}), "bonly1": ("py_bonly", {"ENOMOTO_T_COEF_TIGHTEN_EXACT": "1"}), "highs": ("py_utip", {})}
ARMS |= {k + "p": (d, e | {"ENOMOTO_MIP_PRECHAIN": "0"}) for k, (d, e) in list(ARMS.items()) if k != "highs"}
inf = float("inf"); TL = {"none": None}.get(os.environ.get("UF_TL"), float(os.environ.get("UF_TL", "20").replace("none", "20")))  # UF_TL=none は上限なし (ENOMOTO だけ)
def ours(lp, th):
    from enomoto_solver import Model
    _, lo, up, c, it, rows, a, b = lp; M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(k * x for k, x in zip(c, xs)))
    for r, l, u in zip(rows, a, b):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=th, time_limit=TL, log=False); return s.status, s.objective, [x.value for x in xs] if s.status == "optimal" else None
def highs(lp, th=1, fix=None):
    import highspy; _, lo, up, c, it, rows, a, b = lp; h = highspy.Highs(); K = highspy.kHighsInf
    for k, v in dict(output_flag=False, mip_rel_gap=1e-9, threads=th, time_limit=TL or 1e9).items(): h.setOptionValue(k, v)
    if fix is not None: h.setOptionValue("presolve", "off"); h.setOptionValue("primal_feasibility_tolerance", 1e-9)
    for j in range(len(lo)):
        l, u = (fix[j], fix[j]) if fix is not None and it[j] else (lo[j], up[j]); h.addVar(max(l, -K), min(u, K)); h.changeColCost(j, c[j])
        if it[j] and fix is None: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, a, b): h.addRow(max(l, -K), min(u, K), len(r), [j for j, _ in r], [v for _, v in r])
    h.run(); st = h.modelStatusToString(h.getModelStatus()).lower(); return st, h.getInfo().objective_function_value, list(h.getSolution().col_value) if st == "optimal" else None
def worker(arm, th, perm, s0, n):
    from gen import gen; f = highs if arm == "highs" else ours
    for s in range(s0, s0 + n):
        print(json.dumps({"start": s}), flush=True); t = time.time()
        try: st, o, x = f(gen(s, perm), th)
        except BaseException as e: st, o, x = "exception " + repr(e)[:200], None, None
        print(json.dumps(dict(s=s, st=st, o=o, x=x, t=round(time.time() - t, 3))), flush=True)
def chunk(a):
    arm, th, perm, s0, n = a; d, e = ARMS[arm]; out = []; end = s0 + n
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | e | dict(PYTHONPATH=f"{S}/{d}", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=str(th))
    while s0 < end:
        try: p = subprocess.run([sys.executable, "-B", __file__, "--worker", arm, str(th), str(perm), str(s0), str(end - s0)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60 + 25 * (end - s0)); O, rc, er = p.stdout, p.returncode, p.stderr[-300:]
        except subprocess.TimeoutExpired as x: O, rc, er = (x.stdout or b"").decode(), "hang", ""
        cur = None
        for l in O.splitlines():
            try: d_ = json.loads(l)
            except ValueError: continue
            if "start" in d_: cur = d_["start"]
            else: out.append(l); s0 = d_["s"] + 1; cur = None
        if s0 < end:
            cur = s0 if cur is None else cur; out.append(json.dumps(dict(s=cur, st=f"crash {rc}", o=None, x=None, t=0, err=er))); s0 = cur + 1
    return out
if __name__ == "__main__":
    if sys.argv[1] == "--worker": worker(sys.argv[2], *map(int, sys.argv[3:7]))
    else:
        from concurrent.futures import ThreadPoolExecutor
        arm, th, perm, s0, n, out = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]; J = int(sys.argv[7]) if len(sys.argv) > 7 else 4
        with ThreadPoolExecutor(J) as ex, open(out, "w") as f:
            for o in ex.map(chunk, [(arm, th, perm, k, min(200, s0 + n - k)) for k in range(s0, s0 + n, 200)]): f.write("".join(l + "\n" for l in o)); f.flush()
