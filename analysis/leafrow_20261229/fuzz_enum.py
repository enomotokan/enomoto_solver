"""LEAFROW の突き合わせ: 連続列のある小さい問題を、整数列の全列挙 + 連続列の LP (HiGHS) と比べる。
使い方: python3 analysis/leafrow_20261229/fuzz_enum.py 件数 [開始の種]   (環境変数はそのまま渡る。スレッド数は ENOMOTO_MIP_THREADS)
型 (種で回す): fc 固定費つきの流れ、ls ロットサイズ (容量・需要の桁を 1〜1e6 で変える)、mix 一般の行 (負の下限・等式・一般整数)。
SOL=ファイル を付けると、列挙の最適解をそこへ書いてから解く (ENOMOTO_MIP_DEBUG_SOL の検算用、1 行 1 列)。"""
import itertools, os, random, sys, time
import highspy
from enomoto_solver import Model
inf = float("inf")
K = highspy.kHighsInf


def fc(g):
    nn = g.randint(3, 5)
    arcs = {(g.randrange(v), v) for v in range(1, nn)}
    for _ in range(g.randint(1, 5)):
        a, b = g.randrange(nn), g.randrange(nn)
        if a != b:
            arcs.add((a, b))
    arcs = sorted(arcs)[:9]
    sc = 10.0 ** g.choice([0, 0, 1, 3, 5])
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    m = len(arcs)
    for _ in arcs:
        lo.append(0.0); up.append(sc * g.randint(2, 9)); c.append(round(g.uniform(0, 5), g.choice([0, 2])) / sc); it.append(False)
    for e in range(m):
        lo.append(0.0); up.append(1.0); c.append(float(g.randint(1, 20))); it.append(True)
        rows.append([(e, 1.0), (m + e, -up[e])]); rlo.append(-inf); rup.append(0.0)
    for v in range(1, nn):
        r = [(e, 1.0 if a[1] == v else -1.0) for e, a in enumerate(arcs) if v in a]
        if r:
            d = sc * g.randint(0, 5)
            rows.append(r); rlo.append(d); rup.append(d if g.random() < 0.5 else inf)
    if g.random() < 0.5:
        rows.append([(m + e, 1.0) for e in range(m)]); rlo.append(-inf); rup.append(float(g.randint(1, m)))
    return lo, up, c, it, rows, rlo, rup


def ls(g):
    T = g.randint(3, 8)
    sc = 10.0 ** g.choice([0, 1, 2, 4, 6])
    d = [round(sc * g.uniform(0, 5), g.choice([0, 3])) for _ in range(T)]
    cap = [round(sc * g.uniform(3, 9), g.choice([0, 3])) for _ in range(T)]
    # x_t (生産)、s_t (在庫)、y_t (段取り)、w (台数、0..2)
    lo = [0.0] * (3 * T) + [0.0]
    up = cap + [sc * g.randint(4, 20) for _ in range(T)] + [1.0] * T + [2.0]
    c = [round(g.uniform(0, 3), 2) / sc for _ in range(T)] + [round(g.uniform(0, 2), 2) / sc for _ in range(T)] + [float(g.randint(1, 15)) for _ in range(T)] + [float(g.randint(1, 9))]
    it = [False] * (2 * T) + [True] * (T + 1)
    rows, rlo, rup = [], [], []
    for t in range(T):
        rows.append([(t, 1.0), (2 * T + t, -cap[t])]); rlo.append(-inf); rup.append(0.0)
        r = [(t, 1.0), (T + t, -1.0)] + ([(T + t - 1, 1.0)] if t else [])
        rows.append(r); rlo.append(d[t]); rup.append(d[t])
    rows.append([(t, 1.0) for t in range(T)] + [(3 * T, -round(sc * g.uniform(5, 15), 2))]); rlo.append(-inf); rup.append(sum(d) * g.uniform(0.3, 1.0))
    return lo, up, c, it, rows, rlo, rup


def mix(g):
    ni, nc = g.randint(2, 6), g.randint(1, 5)
    n = ni + nc
    lo, up, c, it = [], [], [], []
    for j in range(n):
        i = j < ni
        l = float(g.randint(-2, 0)); u = l + (g.choice([1, 1, 2, 3]) if i else g.randint(1, 12))
        lo.append(l); up.append(u); c.append(round(g.uniform(-10, 10), g.choice([0, 2]))); it.append(i)
    o = list(range(n)); g.shuffle(o)
    lo, up, c, it = ([v[k] for k in o] for v in (lo, up, c, it))
    x0 = [float(g.randint(int(lo[j]), int(up[j]))) if it[j] else g.uniform(lo[j], up[j]) for j in range(n)]
    rows, rlo, rup = [], [], []
    for _ in range(g.randint(2, 8)):
        js = g.sample(range(n), g.randint(2, n))
        big = 10.0 ** g.choice([0, 0, 1, 3])
        r = [(j, round(g.uniform(-9, 9) * (big if not it[j] or g.random() < 0.3 else 1.0), g.choice([0, 3]))) for j in js]
        r = [(j, v) for j, v in r if v]
        if len(r) < 2:
            continue
        a = sum(v * x0[j] for j, v in r)
        t = g.randrange(5)
        s = g.uniform(-0.5, 3)
        rows.append(r); rlo.append(a - s if t in (0, 2) else (a if t == 3 and any(not it[j] for j, _ in r) else -inf)); rup.append(a + abs(s) if t in (1, 2, 4) else (a if t == 3 and any(not it[j] for j, _ in r) else inf))
    return lo, up, c, it, rows, rlo, rup


def brute(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("presolve", "off")
    for t in ("primal_feasibility_tolerance", "dual_feasibility_tolerance"):
        h.setOptionValue(t, 1e-9)
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    I = [j for j in range(len(lo)) if it[j]]
    best, bx = inf, None
    for v in itertools.product(*[range(int(lo[j]), int(up[j]) + 1) for j in I]):
        for j, w in zip(I, v):
            h.changeColBounds(j, float(w), float(w))
        h.run()
        st = h.getModelStatus()
        if st == highspy.HighsModelStatus.kOptimal:
            z = h.getInfo().objective_function_value
            if z < best:
                best, bx = z, list(h.getSolution().col_value)
        elif st != highspy.HighsModelStatus.kInfeasible:
            return None, None
    return best, bx


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model()
    xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u:
            M.add_constraint(e == l)
        else:
            if l > -inf:
                M.add_constraint(e >= l)
            if u < inf:
                M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")))
    return s.status, s.objective


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = skip = infeas = 0
t0 = time.time()
for seed in range(start, start + N):
    g = random.Random(seed)
    kind = (fc, ls, mix)[seed % 3]
    lp = kind(g)
    z, x = brute(lp)
    if z is None:
        skip += 1
        continue
    if os.environ.get("SOL") and x is None:  # デバッグ解がないので飛ばす
        skip += 1
        continue
    if os.environ.get("SOL"):
        with open(os.environ["SOL"], "w") as f:
            f.write("".join(f"{(round(v) if i else v)!r}\n" for v, i in zip(x, lp[3])) if x else "")
    print("seed", seed, file=sys.stderr, flush=True)
    st, o = ours(lp)
    infeas += x is None
    ok = st == "infeasible" if x is None else st == "optimal" and abs(o - z) <= 1e-6 * (1 + abs(z))
    if not ok:
        bad += 1
        print("BAD seed", seed, kind.__name__, "brute", z, "ours", st, o, flush=True)
print(f"bad {bad} of {N} (実行不能 {infeas}、列挙の LP が決まらず飛ばした {skip}) {time.time() - t0:.1f}s")
