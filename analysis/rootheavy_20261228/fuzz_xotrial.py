"""c (ENOMOTO_XO_PUSH_TRIAL) の試しが実際に始まる LP の fuzz: 最適面の大きい (費用が少ない種類の小さな整数の) 輸送・割当・被覆の形の LP を乱数で作り、
1T の内点法 + クロスオーバーで解いて HiGHS と状態・目的値を比べる。試しを必ず始めさせるため下駄と倍数を 0 近くにして呼ぶ:
ENOMOTO_XO_PUSH_TRIAL=1 ENOMOTO_T_XO_PUSH_TRIAL_BASE=0 ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR=1e-9 ENOMOTO_DEBUG_CROSSOVER=1 python3 fuzz_xotrial.py 問題数 [開始の種] 2> ログ
(試しの始まった数・勝った数は、ログの「superbasics left after」の行を数える)"""
import random, sys, highspy
from enomoto_solver import Model
inf = float("inf")
def gen(seed):
    g = random.Random(seed); k = g.randrange(3); lo, up, c, rows = [], [], [], []
    costs = [float(v) for v in g.sample(range(0, 6), g.randint(1, 3))]
    if k < 2:  # 輸送 (k=1 は一部の辺に容量)
        a, b = g.randint(8, 25), g.randint(8, 25); d = [g.randint(1, 9) for _ in range(b)]; T = sum(d); s = [T // a + (i < T % a) for i in range(a)]
        slack = g.random() < 0.5
        for i in range(a):
            for j in range(b): lo.append(0.0); up.append(float(g.randint(2, 9)) if k == 1 and g.random() < 0.3 else inf); c.append(g.choice(costs))
        for i in range(a): rows.append(([(i * b + j, 1.0) for j in range(b)], -inf if slack else float(s[i]), float(s[i] + (g.randint(0, 3) if slack else 0))))
        for j in range(b): rows.append(([(i * b + j, 1.0) for i in range(a)], float(d[j]), float(d[j])))
    else:  # 被覆・詰め込みの混ざった形
        n, m = g.randint(60, 300), g.randint(20, 80)
        for _ in range(n): lo.append(0.0); up.append(g.choice([1.0, 1.0, 3.0, inf])); c.append(g.choice(costs) + 1.0)
        for _ in range(m):
            r = [(j, float(g.randint(1, 3))) for j in g.sample(range(n), g.randint(3, 25))]
            rows.append((r, float(g.randint(1, 4)), inf))
    return lo, up, c, rows
def highs(p):
    lo, up, c, rows = p; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    for l, u, v in zip(lo, up, c): h.addCol(v, l, u, 0, [], [])
    for r, l, u in rows: h.addRow(l, u, len(r), [j for j, _ in r], [v for _, v in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()).lower(), h.getObjectiveValue()
def ours(p):
    lo, up, c, rows = p; M = Model(); xs = [M.add_variable(float, l, u) for l, u in zip(lo, up)]; M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in rows:
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(lp_solver="ipm_crossover", threads=1, distinguish_infeasible_unbounded=True); x = [v.value for v in xs] if s.status == "optimal" else None
    v = 0.0 if x is None else max([0.0] + [max(l - y, y - u) for y, l, u in zip(x, lo, up)] + [max(l - t, t - u) for r, l, u in rows for t in [sum(a * x[j] for j, a in r)]])
    return s.status, s.objective, v
N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = 0; cnt = {}
for seed in range(st, st + N):
    p = gen(seed); hs, ho = highs(p); s, o, v = ours(p); cnt[hs] = cnt.get(hs, 0) + 1
    if s != hs or (s == "optimal" and (abs(o - ho) > 1e-6 * (1 + abs(ho)) or v > 1e-6)): bad += 1; print("BAD seed", seed, s, o, v, "highs", hs, ho)
print(f"bad {bad} of {N}", cnt)
