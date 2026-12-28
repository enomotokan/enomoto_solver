"""「1 つだけ選ぶ」組で切り替わる線形の系 (control30 の形) の乱数生成で、解を切っていないかを見る: python3 fuzz_switch.py 件数 [開始シード] [--wide]
SPPHULL の検査用。正しい値は、組の選び方を全部並べ、選び方ごとに連続だけの小さな LP (大 M の行なし) を HiGHS で解いて出す (大 M の許容の漏れが入らない)。
- 状態 x_t (1〜2 本、下限・上限なし)、選び方 w_{t,k} (Σ_k w = 1)、操作 u_t ∈ [0, 1]。x_{t+1} = A_k x_t + b_k + e u_t
- 形 0: x_{t+1} = Σ_k v_{t,k} + e u、|v_{t,k} − A_k x_t − b_k| ≤ M (1 − w)、|v| ≤ M w (control30 の形)。形 1: v なしで x_{t+1} を直接大 M で縛る。形 2: x_t を k ごとに分けた写し z_{t,k}、|z| ≤ M w、Σ z = x_t
- M は 1e2〜1e7。--wide は A・b・目的の大きさを 1e-3〜1e3 に散らす。まれに x に上限、Σ w = 1 の一部に固定
bad = 正しい値より悪い・実行不能と言った・正しくは実行不能なのに破れのない解がないのに最適と言った。leak = 正しい値より良い (大 M × 整数の許容の漏れ、札なしと比べる)"""
import itertools, os, random, sys, time
import highspy
from enomoto_solver import Model
inf = float("inf"); K = highspy.kHighsInf; WIDE = "--wide" in sys.argv; AV = [a for a in sys.argv[1:] if a[0] != "-"]
def gen(seed):
    g = random.Random(f"{seed}{WIDE}"); nx = g.randint(1, 2); k = g.randint(2, 3); T = g.randint(2, 4 if k == 3 else 6); form = g.randint(0, 2); M = 10.0 ** g.randint(2, 7)
    mag = (lambda: 10 ** g.uniform(-3, 3)) if WIDE else (lambda: 1.0)
    A = [[[round(g.uniform(-1.2, 1.2), 3) if g.random() < 0.8 else 0.0 for _ in range(nx)] for _ in range(nx)] for _ in range(k)]
    b = [[round(g.uniform(-2, 2) * mag(), 4) if g.random() < 0.7 else 0.0 for _ in range(nx)] for _ in range(k)]; e = [round(g.uniform(-1, 1) * mag(), 4) if g.random() < 0.5 else 0.0 for _ in range(nx)]
    x0 = [round(g.uniform(-3, 3), 3) for _ in range(nx)]; cx = [[round(g.uniform(-2, 2) * mag(), 4) if g.random() < 0.6 or t == T else 0.0 for _ in range(nx)] for t in range(T + 1)]
    cu = [round(g.uniform(-1, 1), 3) for _ in range(T)]; cw = [[round(g.uniform(0, 1), 3) if g.random() < 0.5 else 0.0 for _ in range(k)] for _ in range(T)]; bd = {(t, i): round(g.uniform(-1, 4), 2) for t in range(1, T + 1) for i in range(nx) if g.random() < 0.1}
    return nx, k, T, form, M, A, b, e, x0, cx, cu, cw, bd
def truth(q):
    """(最小値 or None, 動く値の最大)。x を u の一次式で書いて LP を解く"""
    nx, k, T, form, M, A, b, e, x0, cx, cu, cw, bd = q; best = None; amax = 0.0
    for s in itertools.product(range(k), repeat=T):
        X = [[(x0[i], [0.0] * T) for i in range(nx)]]
        for t in range(T):
            n = []
            for i in range(nx):
                c0 = b[s[t]][i] + sum(A[s[t]][i][j] * X[t][j][0] for j in range(nx)); cc = [sum(A[s[t]][i][j] * X[t][j][1][r] for j in range(nx)) for r in range(T)]; cc[t] += e[i]; n.append((c0, cc))
            X.append(n)
        amax = max(amax, max(abs(c0) + sum(map(abs, cc)) for r in X for c0, cc in r)); o0 = sum(cx[t][i] * X[t][i][0] for t in range(T + 1) for i in range(nx)) + sum(cw[t][s[t]] for t in range(T)); oc = [cu[r] + sum(cx[t][i] * X[t][i][1][r] for t in range(T + 1) for i in range(nx)) for r in range(T)]
        if not bd: v = o0 + sum(min(0.0, c) for c in oc)
        else:
            h = highspy.Highs(); h.setOptionValue("output_flag", False)
            for r in range(T): h.addVar(0.0, 1.0); h.changeColCost(r, oc[r])
            for (t, i), up in bd.items(): c0, cc = X[t][i]; h.addRow(-K, up - c0, T, list(range(T)), cc)
            h.run()
            if h.modelStatusToString(h.getModelStatus()) != "Optimal": continue
            v = o0 + h.getInfo().objective_function_value
        best = v if best is None else min(best, v)
    return best, amax
def ours(q):
    nx, k, T, form, M, A, b, e, x0, cx, cu, cw, bd = q; m = Model(); x = [[m.add_variable(float, -inf, bd.get((t, i), inf)) for i in range(nx)] for t in range(T + 1)]; u = [m.add_variable(float, 0, 1) for _ in range(T)]; w = [[m.add_variable(int, 0, 1) for _ in range(k)] for _ in range(T)]
    for i in range(nx): m.add_constraint(1.0 * x[0][i] == x0[i])
    for t in range(T):
        m.add_constraint(sum(1.0 * a for a in w[t]) == 1); v = [[m.add_variable(float, -inf, inf) for _ in range(nx)] for _ in range(k)] if form != 1 else None
        for i in range(nx):
            if form == 0: m.add_constraint(1.0 * x[t + 1][i] - sum(1.0 * v[r][i] for r in range(k)) - e[i] * u[t] == 0)
            if form == 2: m.add_constraint(1.0 * x[t][i] - sum(1.0 * v[r][i] for r in range(k)) == 0); m.add_constraint(1.0 * x[t + 1][i] - e[i] * u[t] - sum(A[r][i][j] * v[r][j] for r in range(k) for j in range(nx)) - sum(b[r][i] * w[t][r] for r in range(k)) == 0)
            for r in range(k):
                if form != 1: m.add_constraint(1.0 * v[r][i] - M * w[t][r] <= 0); m.add_constraint(1.0 * v[r][i] + M * w[t][r] >= 0)
                if form != 2:
                    f = (1.0 * v[r][i] if form == 0 else 1.0 * x[t + 1][i] - e[i] * u[t]) - sum(A[r][i][j] * x[t][j] for j in range(nx)); m.add_constraint(f + M * w[t][r] <= b[r][i] + M); m.add_constraint(f - M * w[t][r] >= b[r][i] - M)
    m.set_objective(sum(cx[t][i] * x[t][i] for t in range(T + 1) for i in range(nx)) + sum(a * z for a, z in zip(cu, u)) + sum(cw[t][r] * w[t][r] for t in range(T) for r in range(k)))
    s = m.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1"))); return s.status, s.objective
if __name__ == "__main__":
    N = int(AV[0]); st = int(AV[1]) if len(AV) > 1 else 0; bad = leak = skip = inf_ = 0; t0 = time.time()
    for sd in range(st, st + N):
        q = gen(sd); tr, amax = truth(q)
        if amax * 3 > q[4]: skip += 1; continue  # M が足りない (大 M の行が効いてしまう) 問題は対象外
        s, o = ours(q); tol = 1e-6 * (1 + abs(tr or 0)) + 1e-6 * amax
        if tr is None:
            inf_ += 1
            if s != "infeasible": leak += 1
        elif s != "optimal" or o > tr + tol: bad += 1; print("bad seed", sd, "truth", tr, "ours", s, o, "form", q[3], "M", q[4], "amax", amax, flush=True)
        elif o < tr - tol: leak += 1
    print(f"bad {bad} of {N} skip {skip} infeasible {inf_} leak {leak} time {time.time() - t0:.1f}")
