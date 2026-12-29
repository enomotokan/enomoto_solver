"""fuzz_enum の seed 10035 (4T で止まる) を 1 回解く。引数: スレッド数 [time_limit] [node_limit] [seed]。ログは ENOMOTO_MIP_LOG=1 で標準エラー。"""
import random, sys, time
import numpy as np
from math import inf
from enomoto_solver import Model

def gen(seed):
    g = random.Random(seed)
    while True:
        nb = g.randint(5, 10); ni = g.randint(0, 3)
        U = [1] * nb + [g.randint(2, 4) for _ in range(ni)]
        if np.prod([u + 1 for u in U]) <= 150000:
            break
    n0 = nb + ni; lo = [0.0] * n0; up = [float(u) for u in U]; c = [float(g.randint(-9, 6)) for _ in range(n0)]
    rows, rlo, rup, cyc = [], [], [], []  # cyc: (足した係数 {j: a}, 右辺) — 全列挙で使う
    ints = list(range(n0)); g.shuffle(ints); at = set()
    for _ in range(g.randint(1, 2)):
        if len(ints) < 1:
            break
        S = [ints.pop() for _ in range(min(len(ints), g.randint(1, 4)))]
        k = g.randint(2, 4); T = list(range(len(lo), len(lo) + k))
        lo += [0.0] * k; up += [1e5] * k; c += [0.0] * k
        sg = g.choice([1, -1]); slack = 0 if g.random() < 0.7 else g.randint(1, 3)
        tot = {j: 0.0 for j in S}; R = 0.0
        for i in range(k):
            a = {j: float(g.randint(1, 5)) for j in S}
            # sg > 0: y_i − y_{i+1} − Σ a x ≥ −s_i (足すと Σ a x ≤ s)、sg < 0: y_i − y_{i+1} + Σ a x ≥ Σ a u − s_i (足すと Σ a (u − x) ≤ s)
            s_i = slack if i == 0 else 0
            L = (-s_i) if sg > 0 else sum(a[j] * up[j] for j in S) - s_i
            rows.append([(T[i], 1.0), (T[(i + 1) % k], -1.0)] + [(j, -sg * a[j]) for j in S]); rlo.append(float(L)); rup.append(inf)
            for j in S:
                tot[j] += -sg * a[j]
            R += L
        cyc.append((tot, R))
        for j in S:  # 目的は張り付きから離れたい向き
            c[j] = -abs(c[j]) - 1 if sg > 0 else abs(c[j]) + 1
            at.add(j)
    pool = list(range(n0))
    for _ in range(g.randint(1, 4)):  # ナップサック
        xs = g.sample(pool, g.randint(2, min(6, n0)))
        rows.append([(j, float(g.randint(1, 9))) for j in xs]); rlo.append(-inf); rup.append(float(g.randint(8, 30)))
    for _ in range(g.randint(0, 2)):  # 被覆
        xs = g.sample(pool, g.randint(2, min(5, n0)))
        rows.append([(j, float(g.randint(1, 4))) for j in xs]); rlo.append(1.0); rup.append(inf)
    return n0, lo, up, c, rows, rlo, rup, cyc



# 並べ替え: perm.py スレッド数 time_limit seed 並び ("id"・"h"・乱数の種の整数)。h は 10035 の REORDER h の順 (新しい列 q は元の cp[q])
th = int(sys.argv[1]); tl = float(sys.argv[2]); seed = int(sys.argv[3]); how = sys.argv[4]
n0, lo, up, c, rows, rlo, rup, cyc = gen(seed)
n, m = len(lo), len(rows)
if how == "id":
    cp, rp = list(range(n)), list(range(m))
elif how == "h":
    cp, rp = [12, 11, 10, 9, 5, 4, 2, 0, 3, 8, 6, 1, 13, 14, 7], [2, 3, 1, 0, 7, 8, 6, 5, 4]
else:
    g = random.Random(int(how)); cp, rp = list(range(n)), list(range(m)); g.shuffle(cp); g.shuffle(rp)
assert sorted(cp) == list(range(n)) and sorted(rp) == list(range(m))
M = Model(); xs = {}
for j in cp:
    xs[j] = M.add_variable(int, lo[j], up[j])
M.set_objective(sum(c[j] * xs[j] for j in cp))
for i in rp:
    r, l, u = rows[i], rlo[i], rup[i]
    e = sum(b * xs[j] for j, b in r)
    if l > -inf: M.add_constraint(e >= l)
    if u < inf: M.add_constraint(e <= u)
t0 = time.time()
s = M.solve(mip_rel_gap=1e-9, threads=th, log=False, time_limit=tl)
print(how, s.status, s.objective, f"{time.time()-t0:.2f}", flush=True)
