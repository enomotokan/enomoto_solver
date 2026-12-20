"""対称性の大きい被覆の問題 (実行不能なものを多く含む) で、HiGHS と状態・最適値を突き合わせる
(python scripts/mip_fuzz_sym_infeas.py 問題数 [開始seed])。analysis/stein15inf_crash_20261220 で足した。

stein15inf (MIPLIB 2017) は 15 点の Steiner の 3 つ組 (PG(3,2) の直線 35 本) の被覆 sum_{j in 組} x_j >= 1 に、全部の列の和の
行 (>= 7 と <= 8 の 2 本、同じ中身で境界だけ違う) を足した実行不能な問題で、対称性の検出の探索 (分割の形の比べ) が列と行を取り違えて
panic した。同じ形の問題を作る:
- 組の系: Fano (7 点)・AG(2,3) (9 点)・PG(3,2) (15 点)・巡回の Steiner 系 (13 点) と、乱数の基の組を Z_v で回した巡回の系。
- 行: 組ごとに sum >= 1 (確率 1/4 で sum <= 2 も)。全部の列の和の行を、>= k_lo と <= k_hi の 2 本 (中身が同じ) か 1 本の == k で足す。
  k は被覆の下限 (v / 組の大きさ) の前後から選ぶので、実行不能な問題が多く出る。
- 目的: 全部 1 (群が大きい) か、確率 1/3 で列ごとに 1〜3 の乱数 (群を崩す)。列の番号は確率 1/2 で乱数で並べ替える。
"""
import os, random, sys, time, highspy
try:  # 比較先の highspy の版を 1 行出す (scripts/highs_ver.py)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import highs_ver; highs_ver.report()
except (NameError, ImportError):
    pass
from enomoto_solver import Model

inf = float('inf')


def fano():
    return 7, [[(i + d) % 7 for d in (0, 1, 3)] for i in range(7)]


def ag23():
    pts = [(a, b) for a in range(3) for b in range(3)]
    idx = {p: k for k, p in enumerate(pts)}
    lines = set()
    for p in pts:
        for d in ((0, 1), (1, 0), (1, 1), (1, 2)):
            lines.add(tuple(sorted(idx[((p[0] + t * d[0]) % 3, (p[1] + t * d[1]) % 3)] for t in range(3))))
    return 9, [list(l) for l in sorted(lines)]


def pg32():
    lines = set()
    for a in range(1, 16):
        for b in range(a + 1, 16):
            lines.add(tuple(sorted((a - 1, b - 1, (a ^ b) - 1))))
    return 15, [list(l) for l in sorted(lines)]


def sts13():
    return 13, [[(i + d) % 13 for d in base] for base in ((0, 1, 4), (0, 2, 7)) for i in range(13)]


def cyclic(g):
    v = g.randint(6, 16)
    k = g.randint(2, 4)
    blocks = set()
    for _ in range(g.randint(1, 3)):
        base = g.sample(range(v), k)
        for i in range(v):
            blocks.add(tuple(sorted((x + i) % v for x in base)))
    return v, [list(b) for b in sorted(blocks)]


def gen(seed):
    g = random.Random(seed)
    kind = g.randrange(6)  # 0〜3: 決まった Steiner 系、4・5: 巡回の系
    v, blocks = (fano, ag23, pg32, sts13)[kind]() if kind < 4 else cyclic(g)
    rows, rlo, rup = [], [], []
    pack = g.random() < 0.25
    for b in blocks:
        rows.append([(j, 1.0) for j in b]); rlo.append(1.0); rup.append(2.0 if pack else inf)
    kb = max(len(b) for b in blocks)
    low = -(-v // kb)  # 被覆の下限 (各列は高々 kb 個の点を覆う、の粗い形)
    klo = max(0, low + g.randint(-1, 3))
    khi = klo + g.randint(-1, 2)
    full = [(j, 1.0) for j in range(v)]
    r = g.random()
    if r < 0.6:  # stein15inf の形: 中身が同じで境界だけ違う 2 本
        rows.append(list(full)); rlo.append(float(klo)); rup.append(inf)
        rows.append(list(full)); rlo.append(-inf); rup.append(float(khi))
    elif r < 0.8:
        rows.append(list(full)); rlo.append(float(klo)); rup.append(float(klo))
    else:
        rows.append(list(full)); rlo.append(-inf); rup.append(float(khi))
    c = [float(g.randint(1, 3)) for _ in range(v)] if g.random() < 1 / 3 else [1.0] * v
    lo, up, it = [0.0] * v, [1.0] * v, [True] * v
    if g.random() < 0.5:  # 列の番号を並べ替える
        perm = list(range(v)); g.shuffle(perm)
        rows = [[(perm[j], a) for j, a in r] for r in rows]
        c2 = [0.0] * v
        for j in range(v):
            c2[perm[j]] = c[j]
        c = c2
    return lo, up, c, it, rows, rlo, rup


# HiGHS と自分のソルバーで解く (mip_fuzz_symmetric.py と同じ)
def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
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
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None, log=False)
    return s.status, s.objective


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; ninf = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    if os.environ.get("FUZZ_PROGRESS"): print("start", seed, time.time() - t0, file=sys.stderr, flush=True)
    hs, ho = highs(lp)
    try:
        os_, oo = ours(lp)
    except BaseException as e:  # panic (pyo3_runtime.PanicException は BaseException) も誤りとして数える
        os_, oo = "panic: %s" % str(e)[:120], None
    hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    ninf += hmap == 'infeasible'
    ok = (hmap == os_) and (hmap != 'optimal' or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo)
print("bad", bad, "of", N, "infeasible %d" % ninf, "time %.1f" % (time.time() - t0))
