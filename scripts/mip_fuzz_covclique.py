"""長い詰め込みの行に含まれる短い行と、長い行を短く書き換えられる分割の行を持つ乱数の 0-1 混合問題を作り、HiGHS と最適値を突き合わせる
(python scripts/mip_fuzz_covclique.py 問題数 [開始seed])。試作 `ENOMOTO_MIP_ROWDOM_PRE=c` (PROPROW の書き換えの前に、含まれるクリーク行を消す) の確かめ用。
働いた回数は ENOMOTO_MIP_LOG=1 の `ROWDOM_PRE c: dropped` と `PROPROW s: (a) rewrote` で数える。"""
import os, random, sys, time, highspy
try:  # 比較先の highspy の版を 1 行出す (1.16.1 でなければ警告、scripts/highs_ver.py)。exec で読まれて __file__ がない・見つからないときは黙って飛ばす
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import highs_ver; highs_ver.report()
except (NameError, ImportError):
    pass
from enomoto_solver import Model
inf = float('inf')
def gen(seed):
    g = random.Random(seed); nb = g.randint(40, 110); nc = g.randint(0, 4); n = nb + nc
    lo = [0.0] * n; up = [1.0] * nb + [float(g.randint(3, 10)) for _ in range(nc)]; it = [True] * nb + [False] * nc
    c = [round(-g.random() * 10 - (2 if j < nb else 0), 2) for j in range(n)]
    x0 = [0.0] * n; rows, rlo, rup = [], [], []; used = set()
    def add(r, l, u): rows.append(r); rlo.append(l); rup.append(u)
    for _ in range(g.randint(2, 6)):
        free = [j for j in range(nb) if j not in used]
        if len(free) < 8: break
        E = g.sample(free, g.randint(4, 8)); used.update(E); y = E[0]
        x0[y] = 1.0; k = g.choice([1.0, 1.0, 2.0]); add([(j, k) for j in E], k, k)  # 分割の行。y = 1 で満たす
        for _ in range(g.randint(1, 3)):  # 長い詰め込みの行 = 分割の行から y を除いた列 + ほかの列 (等式を引くと短くなる)
            T = E[1:] + g.sample([j for j in range(nb) if j not in E and x0[j] == 0.0], min(g.randint(1, 5), sum(1 for j in range(nb) if j not in E and x0[j] == 0.0)))
            a = g.choice([1.0, 1.0, 3.0]); add([(j, a) for j in T], -inf, a)
            for _ in range(g.randint(1, 6)):  # それに含まれる短い行 (同じ行・係数の倍・向きの逆も)
                Q = T if g.random() < 0.1 else g.sample(T, g.randint(2, min(4, len(T)))); b = g.choice([1.0, 1.0, 2.0])
                if g.random() < 0.2: add([(j, -b) for j in Q], -b, inf)
                else: add([(j, b) for j in Q], -inf, b)
    for _ in range(g.randint(nb // 2, 2 * nb)):  # ほかの詰め込みの行 (否定の文字も)。x0 で満たされるものだけ
        Q = g.sample(range(nb), g.randint(2, 5)); neg = [Q[0]] if g.random() < 0.2 else []
        if sum((1.0 - x0[j]) if j in neg else x0[j] for j in Q) <= 1.0: add([(j, -1.0 if j in neg else 1.0) for j in Q], -inf, 1.0 - len(neg))
    for _ in range(g.randint(1, 4)):  # ナップサック (連続も)
        r = [(j, float(g.randint(1, 9))) for j in g.sample(range(n), g.randint(3, 10))]; add(r, -inf, float(int(sum(v * x0[j] for j, v in r) + g.randint(0, 6))))
    for j in range(nb, n): add([(j, 1.0), (g.randrange(nb), -up[j])], -inf, 0.0)
    order = list(range(len(rows))); g.shuffle(order)
    return lo, up, c, it, [rows[i] for i in order], [rlo[i] for i in order], [rup[i] for i in order]
def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9)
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
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    return s.status, s.objective
N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo = ours(lp)
    hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    ok = (hmap == os_) and (hmap != 'optimal' or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo)
print("bad", bad, "of", N, "time %.1f" % (time.time() - t0))
