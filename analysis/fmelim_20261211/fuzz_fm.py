"""FMELIM の fuzz (比べ先が実行不能・当方より悪い値を言い、当方の解が元の問題を満たす場合は REFBAD として誤答に数えない): Fourier-Motzkin 消去が効く形 (費用 0 の連続列が、等式でない行にだけ、両向きの係数で何本も現れる) の小さな MIP を乱数で作り、
当方の最適値を HiGHS (前処理を切った解、HiGHS 1.16.1 自身の FM 消去を通さない) と突き合わせ、当方の解が元の問題を満たすかも確かめる。
使い方: python fuzz_fm.py 問題数 [開始の種]   (ENOMOTO_MIP_FMELIM=1 を付けて回す。ENOMOTO_DEBUG_FMELIM=1 で消した列の行が標準エラーに出る)
- 整数列 3〜10 本 (有界)、連続列 2〜8 本。連続列の大半は費用 0 で、上下限は自由・片側・箱をまぜる。
- 行は 3〜14 本の不等式 (片側・範囲) と、整数列だけの等式を少し。連続列は各行に正負どちらの係数でも入れる。
- 範囲の行の上下を入れ替えて空にした行 (実行不能) や、同じ行の反転の組もまぜる (slackcol の空の区間の誤りと同じ形)。"""
import os, random, sys, time
import highspy
try:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts")); import highs_ver; highs_ver.report()
except (NameError, ImportError):
    pass
from enomoto_solver import Model
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    ni = g.randint(3, 10)
    nc = g.randint(2, 8)
    n = ni + nc
    lo, up, c, it = [], [], [], []
    for j in range(n):
        if j < ni:
            l = float(-g.randrange(4)); u = l + 1 + g.randrange(8)
            lo.append(l); up.append(u); c.append(float(round((g.random() - 0.5) * 20))); it.append(True)
        else:
            t = g.randrange(5)
            if t == 0: l, u = -inf, inf
            elif t == 1: l, u = 0.0, inf
            elif t == 2: l, u = -inf, float(g.randrange(10))
            else: l = float(-g.randrange(5)); u = l + g.random() * 10
            lo.append(l); up.append(u); it.append(False)
            c.append(0.0 if g.random() < 0.8 else float(round((g.random() - 0.5) * 10)))
    x0 = []
    for j in range(n):
        a = lo[j] if lo[j] > -inf else -5.0
        b = up[j] if up[j] < inf else a + 10.0
        v = a + (b - a) * g.random()
        if it[j]: v = min(max(round(v), lo[j]), up[j])
        x0.append(v)
    rows, rlo, rup = [], [], []
    m = g.randint(3, 14)
    for _ in range(m):
        r = {}
        for _ in range(1 + g.randrange(3)):
            j = ni + g.randrange(nc); r[j] = float(g.choice([-3, -2, -1, -0.5, 0.5, 1, 2, 3]))
        for _ in range(g.randrange(4)):
            j = g.randrange(ni); v = float(round((g.random() - 0.5) * 10))
            if v != 0: r[j] = v
        r = list(r.items())
        act = sum(v * x0[j] for j, v in r)
        t = g.randrange(24)  # 空になりうる範囲の行は 24 本に 1 本 (多いと実行不能ばかりになる)
        if t <= 8: rlo.append(-inf); rup.append(act + g.random() * 3)
        elif t <= 17: rlo.append(act - g.random() * 3); rup.append(inf)
        elif t <= 22: rlo.append(act - g.random() * 2); rup.append(act + g.random() * 2)
        else:  # 範囲が空になりうる行 (上下を小さく入れ替える)
            d = g.random() * 2 - 0.5; rlo.append(act + d); rup.append(act)
        rows.append(r)
    for _ in range(g.randrange(2)):  # 整数列だけの等式
        r = [(j, float(g.randint(1, 3))) for j in g.sample(range(ni), min(ni, 2))]
        act = sum(v * x0[j] for j, v in r); rows.append(r); rlo.append(act); rup.append(act)
    # 目的を有界にする (全列の絶対値の和の上下を、整数列だけで)
    tot = sum(abs(v) for v in x0[:ni]) + 20
    rows.append([(j, 1.0) for j in range(ni)]); rlo.append(-tot); rup.append(tot)
    for j in range(ni, n):  # 費用のある連続列は有界でないと非有界になりうるので箱を付ける
        if c[j] != 0.0:
            lo[j] = max(lo[j], -20.0); up[j] = min(up[j], 20.0)
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("presolve", "off")
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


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
    return s.status, s.objective, [x.value for x in xs] if s.status == "optimal" else None


def viol(lp, x):
    lo, up, c, it, rows, rlo, rup = lp
    v = 0.0
    for j in range(len(lo)):
        v = max(v, lo[j] - x[j], x[j] - up[j])
        if it[j]: v = max(v, abs(x[j] - round(x[j])))
    for r, l, u in zip(rows, rlo, rup):
        a = sum(cc * x[j] for j, cc in r)
        v = max(v, (l - a) / (1 + abs(l)) if l > -inf else 0.0, (a - u) / (1 + abs(u)) if u < inf else 0.0)
    return v


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; refbad = 0; st = {}; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo, x = ours(lp)
    hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(hs, hs)
    st[os_] = st.get(os_, 0) + 1
    ok = (hmap == os_) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if ok and x is not None and viol(lp, x) > 1e-5:
        ok = False
    # 比べ先の誤り (REFBAD、HEAD5 の 12-11 の指示): 比べ先が「実行不能」か当方より悪い値を言い、当方の解が元の問題を満たすなら当方の誤答と数えない
    if not ok and x is not None and viol(lp, x) <= 1e-5 and (hmap == "infeasible" or (hmap == "optimal" and oo < ho - 1e-6 * (1 + abs(ho)))):
        refbad += 1
        print("REFBAD seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
        continue
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, "viol", viol(lp, x) if x else None, flush=True)
print("bad", bad, "of", N, "refbad", refbad, "status", st, "time %.1f" % (time.time() - t0))
