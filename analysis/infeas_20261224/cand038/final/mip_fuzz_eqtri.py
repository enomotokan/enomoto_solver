"""等式の多い小さな問題 (三角の形の等式を、行の順をでたらめにして、ときどき食い違わせる) を HiGHS と突き合わせる。
前処理の 1 つの段の誤りが答えに出ないかを見る (0.3.7 は、同じ列の 1 列だけの等式 2 本の食い違いを見落とし、実行不能な LP に「最適」と答えた。
analysis/intprobe_20261227)。返した点が元の行・境界を破る量も測る。

使い方: python3 scripts/mip_fuzz_eqtri.py 問題数 [開始 seed] [--kind lp|free|mix|int|all] [--threads 1] [--skip 段,段,...|each]
        [--tunable 名前=値 ...] [--wide-eps]
- kind: lp 連続列だけ、free 自由列あり、mix 無関係な整数列つき (MIP の入口)、int 全列が整数、all 種ごとに順に
- skip: 前処理の段を切る (ENOMOTO_DBG_SKIP)。each なら種ごとに順に 1 段ずつ (切らないを含む)
- tunable: ENOMOTO_T_ROWSINGLETON_TWICE=0 で上の誤りを入れ、出口の確かめ (src/simplex/lpcheck.rs) が止めるかを見る
- wide-eps: 1e-5・1e-8 の食い違いも混ぜる (許容の境目。違いが出ても誤りとは限らない)
問題ごとに fork した子で解き、60 秒で返らなければ「止まり」。結果の最後の行が「誤り 0」なら通り (終了コードも 0)。"""
import argparse, json, os, random, select, signal, sys, tempfile, time
import highspy
from enomoto_solver import Model
STAGES = ["", "eqprop", "oppositepairs", "dualfix", "forcingcol", "slackcol", "dualpropagate", "mipdualprop", "doubleton", "dualfreeineq", "dualtightineq", "sparsify"]
KINDS = ["lp", "free", "mix", "int"]; inf = float("inf")
ap = argparse.ArgumentParser(); ap.add_argument("n", type=int); ap.add_argument("start", type=int, nargs="?", default=0); ap.add_argument("--kind", default="all")
ap.add_argument("--threads", type=int, default=1); ap.add_argument("--skip", default=""); ap.add_argument("--tunable", nargs="*", default=[]); ap.add_argument("--wide-eps", action="store_true")
A = ap.parse_args()


def gen(seed, kind):
    g = random.Random(seed); n = g.randint(4, 12); x0 = [g.randint(0, 6) for _ in range(n)]
    lo, up = [0.0] * n, [float(g.choice([8, 12, 20])) for _ in range(n)]; c = [float(g.randint(-9, 20)) for _ in range(n)]; it = [kind == "int"] * n
    if kind == "free":
        for j in range(n):
            if g.random() < 0.5: lo[j], up[j] = -inf, inf
            elif g.random() < 0.5: up[j] = inf
    eps = [1, -1, 1e-3] + ([1e-5, 1e-8] if A.wide_eps else [2, -2, 1]); rows, rl, ru = [], [], []
    def add(r, k, bad):
        v = float(sum(a * x0[j] for j, a in r.items())) + (g.choice(eps) if bad else 0)
        rows.append([(j, float(a)) for j, a in r.items()]); rl.append(v if k != 1 else -inf); ru.append(v if k != 2 else inf)
    for i in range(n - g.randint(0, 2) + 1):  # 新しい列 1 本 + 前の列 0〜2 本
        j = min(i, n - 1); r = {j: g.choice([1, -1, 2, 3])}
        for k in g.sample(range(j), min(j, g.randint(0, 2))): r[k] = g.choice([1, -1, 2, -3])
        add(r, g.choices([0, 1, 2], [8, 1, 1])[0], g.random() < 0.08)
    for _ in range(g.randint(1, 3)):  # 既にある列だけの余分な等式 (ここで食い違いが出る)
        add({k: g.choice([1, -1, 2]) for k in g.sample(range(n), 2)}, 0, g.random() < 0.4)
    o = list(range(len(rows))); g.shuffle(o); rows, rl, ru = [[v[i] for i in o] for v in (rows, rl, ru)]
    if kind == "mix":
        lo += [0.0, 0.0]; up += [5.0, 5.0]; it += [True, True]; c += [3.0, 4.0]; rows.append([(n, 2.0), (n + 1, 3.0)]); rl.append(4.0); ru.append(inf)
    return lo, up, c, it, rows, rl, ru


def highs(p):
    lo, up, c, it, rows, rl, ru = p; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("threads", 1)
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rl, ru): h.addRow(l, u, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def solve(p):
    lo, up, c, it, rows, rl, ru = p; M = Model(); x = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * v for a, v in zip(c, x)))
    for r, l, u in zip(rows, rl, ru):
        e = sum(b * x[j] for j, b in r)
        if l == u: M.add_constraint(e == l)
        elif l > -inf: M.add_constraint(e >= l)
        else: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=A.threads, log=False)
    if s.status != "optimal": return s.status, None, 0.0
    X = [v.value for v in x]; w = max([0.0] + [max(l - t, t - u) for l, t, u in zip(lo, X, up)])
    for r, l, u in zip(rows, rl, ru): t = sum(b * X[j] for j, b in r); w = max(w, l - t, t - u)
    return s.status, s.objective, w


def child(p, env):
    rd, wr = os.pipe(); pid = os.fork()
    if pid == 0:
        try:
            os.setsid(); d = os.open("/dev/null", os.O_WRONLY); os.dup2(d, 1); os.dup2(d, 2); os.environ.update(env); os.write(wr, json.dumps(solve(p)).encode())
        finally: os._exit(0)
    os.close(wr); ok = select.select([rd], [], [], 60)[0]; b = os.read(rd, 999) if ok else b""; os.close(rd)
    if not ok: os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0); return json.loads(b) if b else ["crash" if ok else "止まり", None, 0.0]


base = dict(t.split("=", 1) for t in A.tunable); bad = 0; tab = {}; worst = 0.0; t0 = time.time()
for s in range(A.start, A.start + A.n):
    kind = KINDS[s % 4] if A.kind == "all" else A.kind; stage = STAGES[s // 4 % len(STAGES)] if A.skip == "each" else A.skip
    p = gen(s, kind); hs, ho = highs(p); a, o, w = child(p, dict(base, **({"ENOMOTO_DBG_SKIP": stage} if stage else {})))
    tab[kind, hs, a] = tab.get((kind, hs, a), 0) + 1; worst = max(worst, w)
    if hs == "Optimal": ok = a == "optimal" and abs(o - ho) <= 1e-5 * (1 + abs(ho)) and w <= 1e-5
    elif hs == "Infeasible": ok = a.startswith("infeasible")
    else: ok = a in ("infeasible_or_unbounded", "unbounded", "infeasible")
    if not ok:
        bad += 1
        if bad <= 10: print(f"違い seed {s} {kind} skip={stage or '-'}: HiGHS {hs} {ho}、当方 {a} {o}、点の破れ {w:.1e}", flush=True)
for k, v in sorted(tab.items()): print("  ", *k, v)
print(f"{A.n} 問 ({A.threads}T)、点の破れの最大 {worst:.1e}、{time.time() - t0:.0f} 秒: 誤り {bad}"); sys.exit(bad > 0)
