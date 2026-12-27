"""scripts/mip_fuzz_*.py の問題を同じプロセスで何度も解き、4T でまれにだけ出る誤答を数える (analysis/dwagg_20261225/rep_smallcoef.py の形を、ほかの fuzz の問題に広げたもの)。
使い方: python3 rep_fuzz.py 名 種の始め 種の数 くり返し [秒の上限 5]      名: mip_fuzz_ の後ろ (clique・bigm など)。`名:型` で型を選ぶ (bigbound:gen・bigbound:rc、eqtri:lp など)
例: ENOMOTO_MIP_THREADS=4 OPENBLAS_NUM_THREADS=1 PYTHONPATH=<版>/python python3 rep_fuzz.py clique 0 20 30
**台が混んでいるときだけ出る誤りを探すので、4 コアの台で 4 本同時に回す** (rep_all.sh)。
比べ先: HiGHS を既定と、前処理なし・許容 1e-9 の 2 通りで解き (子プロセス)、整数を丸めて固定した LP の点を足して、行と境界を 1e-9 で守る点の一番良い値を best とする。
BAD: infeasible なのに best がある (inf)、返した点が行・境界・整数を 1e-6 (行は 1 + |右辺| の倍) より破る (viol)、「最適」の値が best より悪い (worse)、
     下界が best を越える (bound、打ち切りの回も見る)。許しはどれも 1e-6 (1 + |best|)。
REF: 当方の点が正しくて best より良い・HiGHS は実行不能と言う (比べ先の誤り)。1 回ごとに答えが変わるもの (vary) も出す。
出力: 種ごとに、BAD・REF・vary・全部結論なしのどれかなら JSON 1 行。最後に {"end": …} の 1 行 (これがなければ途中で落ちた)。"""
import collections, contextlib, io, json, os, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; S = R / "scripts"; inf = float("inf"); sys.path.insert(0, str(S))
name, s0, K, N = sys.argv[1], *map(int, sys.argv[2:5]); tl = float(sys.argv[5]) if len(sys.argv) > 5 else 5.0
name, _, kind = name.partition(":"); f = S / f"mip_fuzz_{name}.py"; ns = {"__name__": "gen_" + name, "__file__": str(f)}
argv, sys.argv = sys.argv, ["x", "0"]  # 問題数 0 で台本を読み込み、問題の作り方だけを使う
with contextlib.redirect_stdout(io.StringIO()):
    try: exec(compile(f.read_text(), str(f), "exec"), ns)
    except SystemExit: pass
sys.argv = argv
import highspy
from enomoto_solver import Model
TH = int(os.environ.get("ENOMOTO_MIP_THREADS", "4"))


def problem(s):
    """(HiGHS に渡す問題、当方に渡す問題)。普通は同じ"""
    if name == "bigbound":
        lp, upb = ns["gen"](s, kind or ("gen", "rc")[s % 2]); return lp, (lp[0], upb) + tuple(lp[2:])
    if name == "eqtri": lp = ns["gen"](s, kind or ns["KINDS"][s % 4]); return lp, lp
    if name == "roundoff": lp = ns["gen"](s, kind or "vpcdabg"); return lp, ns["noisy"](lp, s, "")
    if name == "tailbits":
        n, c, ex, fl = ns["make"](s); g = lambda rows: ([0.0] * n, [1.0] * n, [float(v) for v in c], [True] * n, [[(j, float(a)) for j, a in t] for t, _, _ in rows],
            [-inf if q == "<=" else float(b) for _, q, b in rows], [inf if q == ">=" else float(b) for _, q, b in rows]); return g(ex), g(fl)
    lp = ns["gen"](s); return lp, lp


def viol(lp, x):
    lo, up, _, it, rows, rl, ru = lp; w = max([0.0] + [max(l - v, v - u, abs(v - round(v)) if i else 0.0) for l, v, u, i in zip(lo, x, up, it)])
    for r, l, u in zip(rows, rl, ru):
        a = sum(b * x[j] for j, b in r)
        if l > -inf: w = max(w, (l - a) / (1 + abs(l)))
        if u < inf: w = max(w, (a - u) / (1 + abs(u)))
    return w


def highs(lp, strict=False, fix=None):
    lo, up, c, it, rows, rl, ru = lp; h = highspy.Highs(); B = highspy.kHighsInf; o = h.setOptionValue
    o("output_flag", False); o("mip_rel_gap", 1e-9); o("threads", 1); o("time_limit", 20.0)
    if strict or fix: o("presolve", "off"); o("mip_feasibility_tolerance", 1e-9); o("primal_feasibility_tolerance", 1e-9)
    for j in range(len(lo)):
        l, u = (fix[j], fix[j]) if fix and it[j] else (lo[j], up[j]); h.addVar(max(l, -B), min(u, B)); h.changeColCost(j, c[j])
        if it[j] and not fix: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rl, ru): h.addRow(max(l, -B), min(u, B), len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); x = list(h.getSolution().col_value); return h.modelStatusToString(h.getModelStatus()), (x if len(x) == len(lo) else None)


def ref(s):
    lp, mine = problem(s); st = []; best = None
    for q in (False, True):
        t, x = highs(lp, q); st.append(t)
        if not x: continue
        x = [float(round(v)) if i else v for v, i in zip(x, lp[3])]; P = [x]
        if any(lp[3]) and not all(lp[3]): P += [y for _, y in [highs(lp, True, x)] if y]
        for y in P:
            y = [float(round(v)) if i else v for v, i in zip(y, lp[3])]
            if viol(mine, y) <= 1e-9: o = sum(a * b for a, b in zip(lp[2], y)); best = o if best is None else min(best, o)
    return st, best


def refs():
    """比べ先は子プロセスで解く (HiGHS の糸を、当方を解くプロセスに残さない)"""
    rd, wr = os.pipe(); pid = os.fork()
    if pid == 0:
        os.close(rd)
        with os.fdopen(wr, "w") as g: json.dump([ref(s) for s in range(s0, s0 + K)], g)
        os._exit(0)
    os.close(wr)
    with os.fdopen(rd) as g: v = g.read()
    os.waitpid(pid, 0); return json.loads(v)


def ours(lp):
    lo, up, c, it, rows, rl, ru = lp; M = Model(); xs = [M.add_variable(int if i else float, l, u) for l, u, i in zip(lo, up, it)]
    M.set_objective(sum((a * x for a, x in zip(c, xs)), 0.0 * xs[0]))
    for r, l, u in zip(rows, rl, ru):
        e = sum((b * xs[j] for j, b in r), 0.0 * xs[0])
        if l == u: M.add_constraint(e == l); continue
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=TH, time_limit=tl, log=False); x = None
    if s.objective is not None:
        with contextlib.suppress(RuntimeError): x = [v.value for v in xs]
    return s.status, s.objective, s.best_bound, x


t0 = time.time(); H = refs(); tot = collections.Counter()
for s, (hs, best) in zip(range(s0, s0 + K), H):
    lp = problem(s)[1]; tol = 1e-6 * (1 + abs(best or 0)); c = collections.Counter(); why = collections.Counter(); val = set(); first = None; t1 = time.time(); n = 0
    while n < N and time.time() - t1 < 60:
        st, v, b, x = ours(lp); n += 1; w = []; c[f"{st} {None if v is None else round(v, 6)}"] += 1
        if st == "optimal": val.add(v)
        elif "infeasible" in st: val.add(inf)
        if best is not None and st == "infeasible": w.append("inf")
        if x is not None and viol(lp, x) > 1e-6: w.append("viol")
        if best is not None and st == "optimal" and v > best + tol: w.append("worse")
        if best is not None and b is not None and b > best + tol: w.append("bound")
        if not w and st == "optimal" and (best is None or v < best - tol): why["ref"] += 1
        for k in w: why[k] += 1
        if w and first is None: first = n
        why["bad"] += bool(w); why["none"] += st not in ("optimal", "infeasible", "unbounded", "infeasible_or_unbounded")
    vary = len(val) > 1 and (inf in val or max(val) - min(val) > tol)
    tot.update(seeds=1, solves=n, bad=why["bad"], badseed=why["bad"] > 0, ref=why["ref"] > 0, vary=vary, none=why["none"])
    if why["bad"] or why["ref"] or vary or why["none"] == n:
        print("\n" + json.dumps(dict(f=name, kind=kind, seed=s, n=n, **why, vary=vary, best=best, highs=hs, values=dict(c.most_common(6)), first=first), ensure_ascii=False), flush=True)
print("\n" + json.dumps(dict(end=name, kind=kind, s0=s0, **tot, sec=round(time.time() - t0)), ensure_ascii=False), flush=True)
