"""hang10035 (10035・40163) 型の生成器: 整数の輪 (y は 0..1e5)。gen・brute は ../acfix_20261226/fuzz_enum.py のもの。
単独: python ring.py スレッド 上限秒 種 [種 ...] (秒と答えを 1 行ずつ JSON で出す)"""
import itertools, json, random, sys, time
import numpy as np
from math import inf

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


def brute(p):
    n0, lo, up, c, rows, rlo, rup, cyc = p
    grid = np.array(list(itertools.product(*[range(int(up[j]) + 1) for j in range(n0)])), dtype=float)
    ok = np.ones(len(grid), bool)
    for r, l, u in zip(rows, rlo, rup):
        if any(j >= n0 for j, _ in r):
            continue  # 輪の行は下で足した形で見る
        t = sum(v * grid[:, j] for j, v in r)
        ok &= (t >= l - 1e-9) & (t <= u + 1e-9)
    for tot, R in cyc:
        ok &= sum(v * grid[:, j] for j, v in tot.items()) >= R - 1e-9
    if not ok.any():
        return inf
    return float((grid[ok] @ np.array(c[:n0])).min())


def solve(p, th, tl=60):
    from enomoto_solver import Model
    n0, lo, up, c, rows, rlo, rup, cyc = p
    M = Model(); x = [M.add_variable(int, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * v for a, v in zip(c, x)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(b * x[j] for j, b in r)
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=th, log=False, time_limit=tl); return str(s.status).lower(), s.objective


if __name__ == "__main__":
    for s in map(int, sys.argv[3:]):
        p = gen(s); t = time.time(); st, o = solve(p, int(sys.argv[1]), float(sys.argv[2])); print(json.dumps(dict(seed=s, status=st, obj=o, sec=round(time.time() - t, 3))), flush=True)
