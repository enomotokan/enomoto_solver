"""片側か両側が無限の連続列が多く、行・目的の行 (暫定解の打ち切り)・0-1 列の含意で初めて有限になる乱数の混合整数問題を作り、HiGHS と突き合わせる
(python scripts/mip_fuzz_infcont.py 問題数 [開始seed])。試作 `ENOMOTO_MIP_LEROWINF` (幅が無限の連続列も 1 本の行で締める) の確かめ用。形は種の下 2 ビットで
0: 最大値の最小化 (z は両側が無限、z >= 整数の式。最適値は行の上に乗る)、1: 固定費つきの流れ (x >= 0 は上限なし、x <= M y と需要の行。目的だけで決まる余りの列つき)、
2: 1 台の機械の日程 (開始時刻は上限なし、どちらが先かの大 M、遅れの和)、3: 正負の両側に無限の列 (|式| の和の最小化)。種 // 4 が奇数なら列と行の係数を
1e-3〜1e3 に散らす (列は尺の変更なので、最適値は同じ形のまま境界の値だけが散る)。食い違いは、前処理なし・許容 1e-9 の HiGHS でも比べ、そちらと合えば
REF (比べ先の側) として別に数える。締めの回数は ENOMOTO_MIP_LEROWINF_DIAG=1 の標準エラーで見る"""
import os, random, sys, time, highspy
try:  # 比較先の highspy の版を 1 行出す (scripts/highs_ver.py)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import highs_ver; highs_ver.report()
except (NameError, ImportError):
    pass
from enomoto_solver import Model
inf = float("inf")


def gen(seed):
    g = random.Random(seed); lo, up, c, it, R = [], [], [], [], []
    def var(l, u, cc, i=False): lo.append(l); up.append(u); c.append(float(cc)); it.append(i); return len(lo) - 1
    def row(r, l, u): R.append(([(j, float(a)) for j, a in r], float(l), float(u)))
    k = seed % 4
    if k == 0:  # z >= 式 (整数列と 0-1 列)。1 つずつ選ぶ割り当ての重さの最大
        m, t = g.randint(2, 4), g.randint(5, 10); z = [var(-inf, inf, g.randint(1, 5)) for _ in range(g.randint(1, 2))]
        y = [[var(0, 1, 0, True) for _ in range(m)] for _ in range(t)]; w = [g.randint(1, 40) + g.choice([0, 0.5, 0.25]) for _ in range(t)]
        for r in y: row([(j, 1) for j in r], 1, 1)
        for q in z:
            for i in range(m): row([(q, 1)] + [(y[s][i], -w[s] * (1 if q == z[0] else g.randint(1, 3))) for s in range(t)], g.randint(-5, 5), inf)
    elif k == 1:  # 需要を満たす量を、固定費つきの口から取る。口の上限は x <= M y の行だけ
        n, d = g.randint(5, 12), g.randint(2, 4); y = [var(0, 1, g.randint(5, 60), True) for _ in range(n)]
        x = [[var(0, inf, g.randint(1, 9)) for _ in range(d)] for _ in range(n)]; o = [var(0, inf, g.randint(20, 40)) for _ in range(d)]
        D = [g.randint(5, 30) for _ in range(d)]
        for i in range(n): row([(j, 1) for j in x[i]] + [(y[i], -g.randint(8, 40))], -inf, 0)
        for e in range(d): row([(x[i][e], 1) for i in range(n)] + [(o[e], 1)], D[e], inf)
    elif k == 2:  # s_i + p_i <= s_j + M (1 - y)。遅れ T_i >= s_i + p_i - 期限
        n = g.randint(3, 6); p = [g.randint(1, 12) for _ in range(n)]; M = sum(p) + 10
        s = [var(g.randint(0, 6), inf, 0) for _ in range(n)]; T = [var(0, inf, g.randint(1, 6)) for _ in range(n)]
        for i in range(n):
            row([(T[i], 1), (s[i], -1)], p[i] - g.randint(2, 25), inf)
            for j in range(i):
                y = var(0, 1, 0, True); row([(s[i], 1), (s[j], -1), (y, M)], -inf, M - p[i]); row([(s[j], 1), (s[i], -1), (y, -M)], -inf, -p[j])
    else:  # e = 整数の式 - b、e は両側無限、a >= |e|
        n = g.randint(4, 8); x = [var(-g.randint(0, 4), g.randint(1, 6), g.choice([0, 0, 1, -1]), True) for _ in range(n)]
        for _ in range(g.randint(2, 5)):
            e = var(-inf, inf, 0); a = var(g.choice([-inf, 0]), inf, g.randint(1, 9)); S = g.sample(x, g.randint(2, n)); b = g.randint(-20, 20) + 0.5
            row([(j, g.choice([-1, 1]) * g.randint(1, 9)) for j in S] + [(e, -1)], b, b); row([(a, 1), (e, -1)], 0, inf); row([(a, 1), (e, 1)], 0, inf)
    if seed // 4 % 2:  # x = f x' と、行ごとの倍率 (10 の冪なので、10 進の値はほぼそのまま)
        f = [1.0 if i else 10.0 ** g.randint(-3, 3) for i in it]; lo, up, c = [l / q for l, q in zip(lo, f)], [u / q for u, q in zip(up, f)], [v * q for v, q in zip(c, f)]
        for i, (r, l, u) in enumerate(R): h = 10.0 ** g.randint(-1, 1); R[i] = ([(j, a * f[j] * h) for j, a in r], l * h, u * h)
    return lo, up, c, it, R


def highs(lp, strict=False):
    lo, up, c, it, R = lp; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    if strict:
        h.setOptionValue("presolve", "off")
        for o in ("mip_feasibility_tolerance", "primal_feasibility_tolerance", "dual_feasibility_tolerance"): h.setOptionValue(o, 1e-9)
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in R: h.addRow(l, u, len(r), [j for j, _ in r], [a for _, a in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()).lower(), h.getInfo().objective_function_value


def ours(lp):
    lo, up, c, it, R = lp; M = Model(); x = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * v for a, v in zip(c, x)), "minimize")
    for r, l, u in R:
        e = sum(a * x[j] for j, a in r)
        if l == u: M.add_constraint(e == l); continue
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None); return s.status, s.objective


if __name__ == "__main__":
    N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = ref = 0; st = {}; t0 = time.time()
    for s in range(s0, s0 + N):
        lp = gen(s); o = ours(lp); h = highs(lp); st[h[0]] = st.get(h[0], 0) + 1
        same = lambda h: h[0] == o[0] and (o[0] != "optimal" or abs(h[1] - o[1]) <= 1e-6 * (1 + abs(h[1])))
        print(f"SEED {s}", file=sys.stderr, flush=True)
        if same(h): continue
        h2 = highs(lp, True); r = same(h2); ref += r; bad += not r
        print("REF" if r else "BAD", s, "形", s % 4, "散り", s // 4 % 2, "highs", *h, "strict", *h2, "ours", *o, flush=True)
    print(f"bad {bad} ref {ref} of {N} {st} time {time.time() - t0:.1f}")
