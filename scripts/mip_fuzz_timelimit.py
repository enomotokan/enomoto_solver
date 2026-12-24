"""短い時間の上限 (0.05〜2 秒) で中くらいの MIP を解き、打ち切りの周りの正しさを数える fuzz
(python scripts/mip_fuzz_timelimit.py 問題数 [開始seed])。スレッド数は ENOMOTO_MIP_THREADS (fuzz_default.sh が置く)。

各問題を HiGHS で上限なしに解いて本当の最適値を取り (20 秒で解けない問題は飛ばす)、当方を種ごとに選んだ短い上限で解いて、次を数える。
- `opt`: 当方が optimal と返したのに、値が HiGHS の最適値と違う (相対 1e-6)。HiGHS が実行不能なのに当方が optimal・解ありと返したときも含む
- `bound`: 当方の下界 (最小化) が HiGHS の最適値を越える (打ち切りでも optimal でも)
- `inf`: 当方が infeasible と返したのに、HiGHS は最適解を持つ
- `sol`: 当方の返した解が、元の行・境界・整数性を破る (1e-6 の許容。HiGHS の最適値より良い目的値の解も含む)
- `over`: 求解 (Model.solve の呼び出し) が上限を 1 秒より多く越えて返った
上のどれかに当たれば bad と数える。打ち切りで返った回の数 (`limited`) も出す: 0 に近いと上限の周りを試せていない。
analysis/tlopt_20261224 (HEAD5 の依頼: dano3_5 の件の後、前から抜けていた検査として一式に入れる)"""
import os, random, sys, time
import highspy
from enomoto_solver import Model

inf = float("inf")
LIMITS = [0.05, 0.1, 0.2, 0.5, 1.0, 2.0]


def gen(seed):
    """種ごとに 3 つの形のどれか: 多次元のナップサック (0-1)、一般の整数と連続の混ざった行 (mip_fuzz_vs_highs.py の大きい版)、
    集合被覆。どれも当方が 0.01〜数秒で解く大きさ"""
    g = random.Random(seed)
    kind = g.randrange(3)
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    if kind == 0:
        n = g.randint(25, 60)
        m = g.randint(3, 10)
        w = [[g.randint(1, 60) for _ in range(n)] for _ in range(m)]
        for j in range(n):
            lo.append(0.0); up.append(1.0); it.append(True)
            c.append(-float(g.randint(1, 80) + sum(w[i][j] for i in range(m)) // m))
        for i in range(m):
            rows.append([(j, float(w[i][j])) for j in range(n)]); rlo.append(-inf); rup.append(float(sum(w[i]) // g.randint(2, 4)))
    elif kind == 1:
        n = g.randint(20, 60)
        m = g.randint(10, 40)
        for j in range(n):
            t = g.randrange(5)
            if t == 0:
                l, u = 0.0, inf
            elif t == 1:
                l = -float(g.randrange(5)); u = l + 1 + g.randrange(10)
            elif t in (2, 3):
                l, u = 0.0, 1.0
            else:
                l, u = -5.0, inf
            lo.append(l); up.append(u); c.append(round((g.random() - 0.5) * 20, 2)); it.append(g.random() < 0.7)
        x0 = []
        for j in range(n):
            v = (lo[j] + (up[j] - lo[j]) * g.random()) if up[j] < inf else lo[j] + 3 * g.random()
            if it[j]:
                v = min(max(round(v), lo[j]), up[j])
            x0.append(v)
        for _ in range(m):
            r = {}
            for _ in range(2 + g.randrange(min(n, 8))):
                j = g.randrange(n); v = float(round((g.random() - 0.5) * 20))
                if v != 0:
                    r[j] = v
            r = list(r.items())
            if not r:
                continue
            act = sum(v * x0[j] for j, v in r)
            t = g.randrange(4)
            if t == 0:
                rlo.append(-inf); rup.append(act + g.random() * 3)
            elif t == 1:
                rlo.append(act - g.random() * 3); rup.append(inf)
            elif t == 2:
                rlo.append(act - g.random() * 2); rup.append(act + g.random() * 2)
            else:
                rlo.append(act); rup.append(act)
            rows.append(r)
        s = sum(abs(v) for v in x0) + 20
        rows.append([(j, 1.0) for j in range(n)]); rlo.append(-inf); rup.append(s)
        rows.append([(j, 1.0) for j in range(n)]); rlo.append(-s); rup.append(inf)
    else:
        n = g.randint(30, 80)
        m = g.randint(20, 60)
        for j in range(n):
            lo.append(0.0); up.append(1.0); it.append(True); c.append(float(g.randint(1, 30)))
        for _ in range(m):
            k = g.randint(2, 6)
            rows.append([(j, 1.0) for j in sorted(g.sample(range(n), k))]); rlo.append(1.0); rup.append(inf)
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("time_limit", 20.0)
    h.setOptionValue("threads", 1)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]:
            h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(lp, tl, th):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u:
            M.add_constraint(e == l)
        else:
            if l > -inf:
                M.add_constraint(e >= l)
            if u < inf:
                M.add_constraint(e <= u)
    t0 = time.perf_counter()
    s = M.solve(mip_rel_gap=1e-9, time_limit=tl, threads=th, log=False)
    secs = time.perf_counter() - t0
    x = None
    if s.objective is not None:
        try:
            x = [v.value for v in xs]
        except RuntimeError:
            x = None
    return s, secs, x


def violation(lp, x):
    lo, up, c, it, rows, rlo, rup = lp
    v = 0.0
    for j, xj in enumerate(x):
        v = max(v, lo[j] - xj, xj - up[j])
        if it[j]:
            v = max(v, abs(xj - round(xj)))
    for r, l, u in zip(rows, rlo, rup):
        a = sum(cv * x[j] for j, cv in r)
        sc = 1.0 + max(abs(l) if l > -inf else 0.0, abs(u) if u < inf else 0.0)
        v = max(v, (l - a) / sc, (a - u) / sc)
    return v


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
th = int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None
cnt = {k: 0 for k in ("opt", "bound", "inf", "sol", "over")}
bad = 0; limited = 0; skipped = 0; worst_over = 0.0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp)
    if hs not in ("Optimal", "Infeasible"):
        skipped += 1
        continue
    tl = random.Random(seed * 7919 + 1).choice(LIMITS)
    s, secs, x = ours(lp, tl, th)
    tol = 1e-6 * (1.0 + abs(ho))
    why = []
    if s.status != "optimal" and s.status != "infeasible":
        limited += 1
    if hs == "Optimal":
        if s.status == "optimal" and (s.objective is None or abs(s.objective - ho) > tol):
            why.append("opt")
        if s.best_bound is not None and s.best_bound > ho + tol:
            why.append("bound")
        if s.status == "infeasible":
            why.append("inf")
        if x is not None and (violation(lp, x) > 1e-6 or (s.objective is not None and s.objective < ho - tol)):
            why.append("sol")
    else:
        if s.status == "optimal" or x is not None:
            why.append("opt" if s.status == "optimal" else "sol")
    over = secs - tl
    worst_over = max(worst_over, over)
    if over > 1.0:
        why.append("over")
    if why:
        bad += 1
        for k in why:
            cnt[k] += 1
        if bad <= 10:
            print("seed", seed, "limit", tl, "highs", hs, ho, "ours", s.status, s.objective, "bound", s.best_bound, "secs %.3f" % secs, "->", ",".join(why))
print("counts", cnt, "limited", limited, "skipped", skipped, "worst over %.3f" % worst_over)
print("bad", bad, "of", N, "time %.1f" % (time.time() - t0))
