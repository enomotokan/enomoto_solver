"""SUBLCG の前段が動く大きさの乱数の MIP で、HiGHS と最適値を突き合わせる: python fuzz_sublcg.py 問題数 [開始の種]
(既存の fuzz 一式の問題は小さく、根で解けてサブ MIP (RINS・RENS・ALNS) が回らない。前段は一度も動かなかった)。
多次元のナップサック・被覆の行に、一般整数・連続列と等式を混ぜた 40〜90 列の問題。比べ先が実行不能・当方より悪い値を言い、
当方の解が元の問題を満たすなら REFBAD として数え、誤答には数えない。ENOMOTO_MIP_REL_GAP=1e-9 で回すこと。"""
import os, random, sys, time
import highspy
from enomoto_solver import Model
inf = float('inf')


def gen(seed):
    g = random.Random(seed)
    n = g.randint(40, 90); m = g.randint(6, 25)
    lo, up, c, it = [], [], [], []
    for j in range(n):
        t = g.randrange(10)
        if t < 7: l, u, i = 0.0, 1.0, True
        elif t < 9: l, u, i = 0.0, float(g.randint(2, 6)), True
        else: l, u, i = 0.0, float(g.randint(1, 10)), False
        lo.append(l); up.append(u); it.append(i); c.append(-float(g.randint(1, 30)) if g.random() < 0.8 else float(g.randint(1, 10)))
    x0 = [round(lo[j] + (up[j] - lo[j]) * g.random()) if it[j] else lo[j] + (up[j] - lo[j]) * g.random() for j in range(n)]
    rows, rlo, rup = [], [], []
    for i in range(m):
        k = g.randint(4, min(n, 20))
        cols = g.sample(range(n), k)
        r = [(j, float(g.randint(1, 15))) for j in cols]
        act = sum(v * x0[j] for j, v in r)
        t = g.randrange(6)
        if t < 4: rlo.append(-inf); rup.append(float(round(act + g.random() * 5)))
        elif t == 4: rlo.append(float(round(act - g.random() * 5))); rup.append(inf)
        else:
            r = [(j, v if g.random() < 0.5 else -v) for j, v in r]; act = sum(v * x0[j] for j, v in r)
            rlo.append(act); rup.append(act)
        rows.append(r)
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9); h.setOptionValue('time_limit', 120.0)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    res = M.solve(time_limit=120.0, mip_rel_gap=1e-9)
    st = str(res.status).lower()
    x = None
    try: x = [res.value(v) for v in xs]
    except Exception: pass  # noqa: BLE001
    return st, res.objective, x


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp
    if x is None or any(v is None for v in x): return False
    for j, v in enumerate(x):
        if v < lo[j] - tol or v > up[j] + tol or (it[j] and abs(v - round(v)) > tol): return False
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if a < l - tol * (1 + abs(l)) or a > u + tol * (1 + abs(u)): return False
    return True


N = int(sys.argv[1]); S0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = refbad = 0; t0 = time.time(); stat = {}
for s in range(S0, S0 + N):
    lp = gen(s)
    hs, hz = highs(lp)
    os_, oz, x = ours(lp)
    stat[os_] = stat.get(os_, 0) + 1
    if 'time' in hs.lower() or 'time' in os_: continue
    if hs == 'Optimal' and 'optimal' in os_:
        if abs(hz - oz) > 1e-6 * max(1.0, abs(hz)):
            if oz < hz - 1e-6 * max(1.0, abs(hz)) and feasible(lp, x):
                refbad += 1; print('REFBAD', s, hs, hz, 'ours', os_, oz, flush=True)
            else:
                bad += 1; print('BAD', s, hs, hz, 'ours', os_, oz, flush=True)
    elif hs == 'Infeasible' and 'infeasible' in os_:
        pass
    elif hs == 'Infeasible' and 'optimal' in os_ and feasible(lp, x):
        refbad += 1; print('REFBAD', s, hs, 'ours', os_, oz, flush=True)
    else:
        bad += 1; print('BAD', s, hs, hz, 'ours', os_, oz, flush=True)
print(f'bad {bad} of {N} refbad {refbad} status {stat} time {time.time() - t0:.1f}', flush=True)
