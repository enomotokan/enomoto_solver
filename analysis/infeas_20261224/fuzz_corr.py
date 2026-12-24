"""連続列が複数の等式を共有し、整数列がほとんど決まってしまう小さな MIP (前処理の「幅の極めて小さな列の固定」と、前処理の中で見つけた解の
扱いの検査。不具合 (b) の形)。種ごとに実行可能な点 x0 から作るので、「実行不能」は HiGHS に関係なく誤り。
    python3 fuzz_corr.py 問題数 [開始の種]"""
import math, os, random, sys
import highspy
from enomoto_solver import Model
inf = float("inf")
WIDE = os.environ.get("CORR_WIDE")  # 連続列の係数の比を 1〜3000 に広げる (ずれが等式の間で増幅される形)


def gen(seed):
    g = random.Random(seed)
    nc, ni = g.randint(2, 4), g.randint(4, 12)
    n = nc + ni
    it = [False] * nc + [True] * ni
    up = [float(g.choice([1, 2, 5])) for _ in range(nc)] + [float(g.choice([1, 1, 1, 2, 5, 20])) for _ in range(ni)]
    x0 = [None] * nc + [g.randint(0, int(u)) for u in up[nc:]]
    rows = []
    # 連続列だけの正則な部分を決める等式 nc 本 (右辺は整数) から連続列の値を決める
    for _ in range(50):
        A = [[(g.randint(1, 60) if not WIDE else g.choice([1, 2, 3, 7, 300, 700, 1000, 3000])) if g.random() < 0.8 else 0 for _ in range(nc)] for _ in range(nc)]
        xc = [g.uniform(0, u) for u in up[:nc]]
        from fractions import Fraction as F
        b = [round(sum(a * v for a, v in zip(r, xc))) for r in A]
        M = [[F(v) for v in r] + [F(q)] for r, q in zip(A, b)]
        ok = True
        for k in range(nc):
            p = next((i for i in range(k, nc) if M[i][k]), None)
            if p is None: ok = False; break
            M[k], M[p] = M[p], M[k]
            M[k] = [v / M[k][k] for v in M[k]]
            for i in range(nc):
                if i != k and M[i][k]: M[i] = [u - M[i][k] * v for u, v in zip(M[i], M[k])]
        if ok and all(0 <= M[k][nc] <= up[k] for k in range(nc)): break
    else:
        return None
    for r, q in zip(A, b):
        js = g.sample(range(nc, n), g.randint(1, min(ni, 5)))
        ints = [(j, float(g.choice([-1, 1]) * g.randint(1, 60))) for j in js]
        rhs = float(q + sum(v * x0[j] for j, v in ints))
        rows.append(([(k, float(a)) for k, a in enumerate(r) if a] + ints, rhs, rhs))
    x0[:nc] = [M[k][nc] for k in range(nc)]
    for _ in range(g.randint(1, 6)):
        js = g.sample(range(nc, n), g.randint(2, min(ni, 6)))
        r = [(j, float(g.randint(1, 30))) for j in js]
        a = float(sum(v * x0[j] for j, v in r))
        rows.append((r, a, a) if g.random() < 0.7 else (r, a - g.randint(0, 3), inf))
    if g.random() < 0.5:  # 大 M
        k, w = g.randrange(nc), float(round(10 ** g.uniform(2, 6)))
        j = g.randrange(nc, n)
        cj = g.randint(1, 20)
        rows.append(([(j, float(cj)), (k, -w)], float(math.floor(cj * x0[j] - w * x0[k]) - g.randint(0, 300)), inf))
    c = [float(g.randint(-9, 9)) for _ in range(n)]
    return up, it, c, rows


def highs(up, it, c, rows):
    h = highspy.Highs()
    for o, v in (("output_flag", False), ("mip_rel_gap", 0.0), ("threads", 1), ("time_limit", 20.0)): h.setOptionValue(o, v)
    for j, u in enumerate(up):
        h.addVar(0.0, u); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    K = highspy.kHighsInf
    for r, l, u in rows: h.addRow(max(l, -K), min(u, K), len(r), [j for j, _ in r], [v for _, v in r])
    h.run()
    return h.modelStatusToString(h.getModelStatus()).lower(), h.getInfo().objective_function_value


def ours(up, it, c, rows):
    M = Model()
    xs = [M.add_variable(int if i else float, 0.0, u) for u, i in zip(up, it)]
    M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in rows:
        e = sum(v * xs[j] for j, v in r)
        M.add_constraint(e == l if l == u else e >= l)
    s = M.solve(threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), mip_rel_gap=0.0, time_limit=30.0)
    return s.status, s.objective


N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = tot = 0
for seed in range(st, st + N):
    P = gen(seed)
    if P is None: continue
    tot += 1
    s, z = ours(*P)
    hs, hz = highs(*P)
    if s != "optimal" or hs == "optimal" and abs(z - hz) > 1e-6 * (1 + abs(hz)):
        bad += 1; print("seed", seed, "ours", s, z, "highs", hs, hz, flush=True)
print(f"bad {bad} of {tot}")
