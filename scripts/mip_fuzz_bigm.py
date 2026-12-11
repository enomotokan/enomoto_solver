"""大 M の順序の式 (1 台の機械のスケジューリング) の乱数生成で、MIP の結果を HiGHS と比べる (analysis/bigm_20261209、試作 BIGMPROP の検査用)。

使い方: python3 scripts/mip_fuzz_bigm.py 件数 [開始シード]
- 仕事 i に開始時刻 s_i (連続か整数、時間窓 [r_i, d_i − p_i]。窓のない仕事は上限なし) と処理時間 p_i (整数か小数)。
- 仕事の対 (i, j) ごとに、どちらが先かの選言を大 M の式で書く。M は 1e2〜1e7 (緩い M・境界に合わせた M・境界のない列もある)。
  - 1 つの y の形: s_i + p_i ≤ s_j + M(1 − y)、s_j + p_j ≤ s_i + M y
  - 2 つの y の形: s_i + p_i ≤ s_j + M(1 − y_ij)、s_j + p_j ≤ s_i + M(1 − y_ji)、y_ij + y_ji = 1 (まれに ≥ 1)
- 機械を使う仕事だけ選ぶ形 (z_i、s_i ≤ U z_i の vub と、M(2 − y − z) の multi の形) も混ぜる。
- 目的は重みつきの完了時刻の和 (と、選んだ仕事の報酬)。時間窓が狭いと実行不能になる。
比べ方: HiGHS を既定と、前処理なし・許容 1e-9 の 2 通りで解き、どちらの解も元の行で確かめる (整数列は丸める、行の許容は 1e-6 × (1 + |右辺|))。
既定の HiGHS は、整数列の上限が小数の問題で前処理が実行不能と誤り (seed 16)、M = 1e7 では整数の許容の内側の y (1e-6) で
行を破る解を返していた (seed 34)。前処理なしの HiGHS も最適を逃すことがある (seed 9 で 168、最適は 135 以下)。
当方の解が破れている、確かめた HiGHS の解のどれかより悪い、確かめた HiGHS の解があるのに実行不能と言った、のどれかなら誤り (bad) とする。
当方の答えがどの HiGHS とも合わないが誤りでないもの (HiGHS が劣る・誤る) は ref_bad として別に数える。
"""
import os, random, sys, time
import highspy
try:  # 比較先の highspy の版を 1 行出す (1.16.1 でなければ警告、scripts/highs_ver.py)。exec で読まれて __file__ がない・見つからないときは黙って飛ばす
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import highs_ver; highs_ver.report()
except (NameError, ImportError):
    pass
from enomoto_solver import Model

inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    n = g.randint(3, 7)
    frac = g.random() < 0.3
    intS = g.random() < 0.3
    p = [round(g.uniform(1, 6), 2) if frac else float(g.randint(1, 6)) for _ in range(n)]
    horizon = sum(p) * g.uniform(0.6, 1.6)
    lo, up, c, it = [], [], [], []
    S = []
    for i in range(n):
        r = float(g.randint(0, int(horizon / 2)))
        win = g.random() < 0.7
        d = r + p[i] + g.uniform(0, horizon) if win else inf
        S.append(len(lo)); lo.append(r); up.append(d - p[i] if win else inf); c.append(float(g.randint(1, 5))); it.append(intS)
    choose = g.random() < 0.3
    Z = []
    if choose:
        for i in range(n):
            Z.append(len(lo)); lo.append(0.0); up.append(1.0); c.append(-float(g.randint(5, 40))); it.append(True)
    rows, rlo, rup = [], [], []
    mode = g.choice(["one", "two", "mix"])
    Mkind = g.choice(["tight", "loose", "huge", "huge7"])
    fin = [u for u in up[: n] if u < inf]
    bigU = (max(fin) if fin else horizon) + max(p) + horizon
    for i in range(n):
        for j in range(i + 1, n):
            if g.random() < 0.15:
                continue  # 順序を問わない対 (重なってよい)
            if Mkind == "tight":
                M1 = M2 = bigU
            elif Mkind == "loose":
                M1 = M2 = bigU * g.uniform(2, 50)
            elif Mkind == "huge":
                M1 = M2 = 1e6
            else:
                M1, M2 = 1e7, g.choice([1e6, 1e7])
            two = mode == "two" or (mode == "mix" and g.random() < 0.5)
            si, sj = S[i], S[j]
            if not two:
                y = len(lo); lo.append(0.0); up.append(1.0); c.append(0.0); it.append(True); ypair = y
                # s_i + p_i ≤ s_j + M(1 − y)  →  s_i − s_j + M y ≤ M − p_i
                rows.append([(si, 1.0), (sj, -1.0), (y, M1)]); rlo.append(-inf); rup.append(M1 - p[i])
                # s_j + p_j ≤ s_i + M y  →  s_j − s_i − M y ≤ −p_j
                rows.append([(sj, 1.0), (si, -1.0), (y, -M2)]); rlo.append(-inf); rup.append(-p[j])
            else:
                y1 = len(lo); lo.append(0.0); up.append(1.0); c.append(0.0); it.append(True)
                y2 = len(lo); lo.append(0.0); up.append(1.0); c.append(0.0); it.append(True); ypair = y1
                rows.append([(si, 1.0), (sj, -1.0), (y1, M1)]); rlo.append(-inf); rup.append(M1 - p[i])
                # ≥ の向きで書いた形も混ぜる: s_i − s_j − M y_ji ≥ p_j − M
                if g.random() < 0.5:
                    rows.append([(sj, 1.0), (si, -1.0), (y2, M2)]); rlo.append(-inf); rup.append(M2 - p[j])
                else:
                    rows.append([(si, 1.0), (sj, -1.0), (y2, -M2)]); rlo.append(p[j] - M2); rup.append(inf)
                if g.random() < 0.85:
                    rows.append([(y1, 1.0), (y2, 1.0)]); rlo.append(1.0); rup.append(1.0)
                else:
                    rows.append([(y1, 1.0), (y2, 1.0)]); rlo.append(1.0); rup.append(inf)
            if choose:
                # multi の形 (0-1 列が 3 つ): s_i + p_i ≤ s_j + M(1 − y) + M(2 − z_i − z_j)。上の行より弱いが、形の検査に足す
                rows.append([(si, 1.0), (sj, -1.0), (ypair, M1), (Z[i], M1), (Z[j], M1)]); rlo.append(-inf); rup.append(3 * M1 - p[i])
    if choose:
        for i in range(n):
            # 選ばない仕事は時刻 0 に置く (s_i ≤ U z_i の vub)
            Ui = up[S[i]] if up[S[i]] < inf else bigU
            if lo[S[i]] > 0:
                lo[S[i]] = 0.0
            rows.append([(S[i], 1.0), (Z[i], -Ui)]); rlo.append(-inf); rup.append(0.0)
    return lo, up, c, it, rows, rlo, rup


def viol(lp, x):
    """解 x (整数列は丸める) の破れ (行・境界) の最大。行の破れは 1 + |右辺| で割る"""
    lo, up, c, it, rows, rlo, rup = lp
    x = [round(v) if it[j] else v for j, v in enumerate(x)]
    w = max([max(lo[j] - x[j], x[j] - up[j], 0.0) for j in range(len(x))] + [0.0])
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if l > -inf: w = max(w, (l - a) / (1 + abs(l)))
        if u < inf: w = max(w, (a - u) / (1 + abs(u)))
    return w, sum(cc * xx for cc, xx in zip(c, x))


def highs(lp, strict=False):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    if strict:
        h.setOptionValue("presolve", "off"); h.setOptionValue("mip_feasibility_tolerance", 1e-9); h.setOptionValue("primal_feasibility_tolerance", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]:
            h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    st = h.modelStatusToString(h.getModelStatus())
    return st, h.getInfo().objective_function_value, (list(h.getSolution().col_value) if st == "Optimal" else None)


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum((cc * x for cc, x in zip(c, xs)), 0.0 * xs[0]))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u:
            M.add_constraint(e == l)
        else:
            if l > -inf:
                M.add_constraint(e >= l)
            if u < inf:
                M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    return s.status, s.objective, ([x.value for x in xs] if s.status == "optimal" else None)


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0; refbad = 0; t0 = time.time(); stats = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        H = [highs(lp), highs(lp, True)]; os_, oo, ox = ours(lp)
        hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(H[0][0], H[0][0])
        stats[hmap] = stats.get(hmap, 0) + 1
        agree = lambda h: {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h[0], h[0]) == os_ and (os_ != "optimal" or abs(h[1] - oo) <= 1e-6 * (1 + abs(h[1])))
        if agree(H[0]) or agree(H[1]):
            continue
        hv = [viol(lp, h[2]) for h in H if h[2]]
        hv = [v for v in hv if v[0] <= 1e-6]
        best = min((v[1] for v in hv), default=None)
        ov = viol(lp, ox) if ox else None
        if (ov is not None and ov[0] > 1e-6) or (best is not None and (os_ != "optimal" or ov[1] > best + 1e-6 * (1 + abs(best)))):
            bad += 1
            if bad <= 10:
                print("seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
        else:
            refbad += 1
            if refbad <= 5:
                print("ref seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
    print("bad", bad, "of", N, stats, "ref_bad", refbad, "time %.1f" % (time.time() - t0))
