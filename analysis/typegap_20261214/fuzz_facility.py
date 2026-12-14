"""試作 IBAGG (ENOMOTO_MIP_IBAGG、src/mip/ibagg.rs) の誤答の検査: 集約した結びつきの行を持つ小さな MIP を乱数で作り、HiGHS と最適値を突き合わせる。
形: 施設 J 個 (y_j は 0-1、固定費)、客 I 人、連続の x_ij ≥ 0 (上限は無限か有限)。
- 結びつき: Σ_i a_ij x_ij ≤ M_j y_j + b_j (a > 0、b は 0 か正)。向きを反転した ≥ の形、等式の需要、≥ の需要、上限つきの需要、
  x の下限が負のもの、整数の x を混ぜた「型に当たらない」行も混ぜる。
- 需要: Σ_j x_ij = d_i か ≥ d_i か ≤ の区間。最小化・最大化。
判定: 状態が同じで、最適値が相対 1e-6 で一致し、当方の点が元の問題を許容誤差 1e-6 で満たすこと。HiGHS が実行不能か当方より悪い値を言い、
当方の解が元の問題を満たすなら REFBAD (比べ先の誤り) とし、誤答に数えない。
使い方: ENOMOTO_MIP_IBAGG=1 python fuzz_facility.py 問題数 [開始seed]。スレッド数は ENOMOTO_MIP_THREADS (既定 1)。"""
import os, random, sys, time
os.environ.setdefault("ENOMOTO_MIP_THREADS", "1")
import highspy
from enomoto_solver import Model
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    I, J = g.randint(2, 7), g.randint(2, 5)
    cols = []  # (lo, up, cost, is_int)
    y = []
    for j in range(J):
        y.append(len(cols)); cols.append((0.0, 1.0, float(g.randint(1, 30)), True))
    x = {}
    for i in range(I):
        for j in range(J):
            lo = 0.0 if g.random() < 0.85 else float(g.choice([-1, 1]))
            up = inf if g.random() < 0.6 else float(g.randint(1, 12))
            isint = g.random() < 0.1
            x[i, j] = len(cols); cols.append((lo, max(up, lo), float(g.randint(0, 9)), isint))
    rows = []  # (coefs, lo, up)
    for j in range(J):
        M = float(g.randint(3, 40)); b = 0.0 if g.random() < 0.7 else float(g.randint(1, 5))
        terms = [(x[i, j], float(g.choice([1, 1, 1, 2, 3]))) for i in range(I) if g.random() < 0.9]
        if g.random() < 0.15:  # 型に当たらない: 符号の混ざった係数
            terms.append((x[g.randrange(I), j], -1.0))
        if g.random() < 0.3:  # ≥ の向きに反転
            rows.append(([(c, -a) for c, a in terms] + [(y[j], M)], -b, inf))
        else:
            rows.append((terms + [(y[j], -M)], -inf, b))
    for i in range(I):
        d = float(g.randint(1, 15))
        terms = [(x[i, j], 1.0) for j in range(J)]
        k = g.random()
        if k < 0.6:
            rows.append((terms, d, d))
        elif k < 0.85:
            rows.append((terms, d, inf))
        else:
            rows.append((terms, d, d + g.randint(0, 5)))
    if g.random() < 0.3:
        rows.append(([(yy, 1.0) for yy in y], 1.0, float(g.randint(1, J))))
    # 同じ列が 2 回出る行は係数を足し合わせる (HiGHS の addRow は重なった添字の行を受け付けない)
    def merge(coefs):
        d = {}
        for c, a in coefs:
            d[c] = d.get(c, 0.0) + a
        return [(c, a) for c, a in d.items() if a != 0.0]
    rows = [(merge(cf), lo, up) for cf, lo, up in rows]
    sense = 1.0 if g.random() < 0.85 else -1.0
    if sense < 0:  # 最大化: 費用を負に (有界にするため x の上限は有限にそろえる)
        cols = [(lo, up if up < inf else 20.0, -c, it) for lo, up, c, it in cols]
    return cols, rows, sense


def solve_highs(cols, rows, sense):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("threads", 1)
    K = highspy.kHighsInf
    for lo, up, c, it in cols:
        h.addVar(lo if lo > -inf else -K, up if up < inf else K)
    for k, (lo, up, c, it) in enumerate(cols):
        h.changeColCost(k, c)
        if it:
            h.changeColIntegrality(k, highspy.HighsVarType.kInteger)
    for coefs, lo, up in rows:
        h.addRow(lo if lo > -inf else -K, up if up < inf else K, len(coefs), [c for c, _ in coefs], [a for _, a in coefs])
    if sense < 0:
        h.changeObjectiveSense(highspy.ObjSense.kMaximize)
    assert h.getNumNz() == sum(len(cf) for cf, _, _ in rows), "HiGHS が行を受け付けていない"
    h.run()
    st = h.getModelStatus()
    if st == highspy.HighsModelStatus.kOptimal:
        return "optimal", h.getInfo().objective_function_value
    if st in (highspy.HighsModelStatus.kInfeasible,):
        return "infeasible", None
    return str(st), None


def solve_ours(cols, rows, sense):
    M = Model()
    xs = [M.add_variable(int if it else float, lo, up) for lo, up, c, it in cols]
    M.set_objective(sum(c * v for (lo, up, c, it), v in zip(cols, xs)), "maximize" if sense < 0 else "minimize")
    for coefs, lo, up in rows:
        e = sum(a * xs[c] for c, a in coefs)
        if lo == up:
            M.add_constraint(e == lo)
        else:
            if lo > -inf: M.add_constraint(e >= lo)
            if up < inf: M.add_constraint(e <= up)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    return s.status, s.objective, ([v.value for v in xs] if s.status == "optimal" else None)


def feasible(cols, rows, x, tol=1e-6):
    for (lo, up, c, it), v in zip(cols, x):
        if v < lo - tol or v > up + tol or (it and abs(v - round(v)) > tol):
            return False
    for coefs, lo, up in rows:
        a = sum(w * x[c] for c, w in coefs)
        if a < lo - tol * (1 + abs(lo)) or a > up + tol * (1 + abs(up)):
            return False
    return True


N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = refbad = 0; t0 = time.time(); st = {}
for seed in range(s0, s0 + N):
    cols, rows, sense = gen(seed)
    hs, hv = solve_highs(cols, rows, sense)
    os_, ov, ox = solve_ours(cols, rows, sense)
    st[os_] = st.get(os_, 0) + 1
    ok = (hs == os_) and (hv is None or abs(hv - ov) <= 1e-6 * max(1.0, abs(hv)))
    if ok and ox is not None:
        ok = feasible(cols, rows, ox) and abs(sum(c * v for (lo, up, c, it), v in zip(cols, ox)) - ov) <= 1e-6 * max(1.0, abs(ov))
    if not ok:
        ours_good = ox is not None and feasible(cols, rows, ox)
        if ours_good and (hs == "infeasible" or (hv is not None and (ov - hv) * sense < 0)):
            refbad += 1; print("REFBAD", seed, hs, hv, os_, ov, flush=True)
        else:
            bad += 1; print("BAD", seed, hs, hv, os_, ov, flush=True)
print("bad", bad, "of", N, "refbad", refbad, "status", st, "time %.1f" % (time.time() - t0))
