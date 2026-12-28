"""和集合のカットの向きの選び方を机上で比べる (control30-3-2-3、HiGHS): python3 sep.py <mps> [a b c]
a = 今の LP の解の写し w = v(t+1,k)/z(t+1,k) を、x(t) の和集合から一番深く切る向きを小さい LP で直接求める (どんな列数でも同じ形)
b = 目的の向きから逆に d(t−1) = A_k^T d(t) をたどった向きの中から、写しの行で深く切る順に、切る物がある間だけ足す (HEAD5 の案)
c = a と同じ向きの選び方で、s を出す時の x(t−1) の範囲を LP の行とは別に持ち (影)、最小を取る点が x(t−1) の和集合の外なら、その点を切る向きを影に足して (時刻 1 まで再帰) から s を出し直す。LP には LP の解を切る行だけ足す
a・b は 1 回の LP の後、時刻の順に 1 度なめ、s は x(t−1) に既に持っている行だけから出す (安全側)。箱の上下限 (和集合、`g` と同じ) は初めから入れる"""
import contextlib, io, sys, time, math, highspy
F, MODES = sys.argv[1], sys.argv[2:]
with contextlib.redirect_stdout(io.StringIO()): sys.argv = ["desk_lp.py", F]; exec(open("desk_lp.py").read())
UB = [x0]
for t in range(1, 31): P = [mul(A[t, k], UB[-1]) for k in range(3)]; UB.append((max(p[0] for p in P), max(p[1] for p in P)))
cnt = [0, 0]
def lp2(c, rows, lo, up):  # 2 列の小さい LP: min c·x、点も返す
    cnt[0] += 1; g = highspy.Highs(); g.setOptionValue("output_flag", False)
    for j in (0, 1): g.addVar(lo[j], up[j]); g.changeColCost(j, c[j])
    for d, s in rows: g.addRow(s, K, 2, [0, 1], list(d))
    g.run(); x = g.getSolution().col_value; return c[0] * x[0] + c[1] * x[1], (x[0], x[1])
def sup(t, d, rows):  # x(t) の和集合での min d·x (場合ごとに x(t−1) の行だけを使う) と、その点
    b = None
    for k in range(3):
        v, x = lp2(T3(t, k, d), rows[t - 1], LB[1][t - 1], UB[t - 1])
        if b is None or v < b[0]: b = (v, mul(A[t, k], x))
    return b
SH = None; EPS = 1e-6
def exact(t, d, rows):  # c 用の sup: 最小の点を影で切り直しながら
    b = None
    for k in range(3):
        while True:
            v, x = lp2(T3(t, k, d), SH[t - 1], LB[1][t - 1], UB[t - 1])
            if t == 1 or (b is not None and v >= b[0]): break  # x(0) は 1 点。もう最小でない場合は直さない
            if (t - 1, x) in OKP: break
            r = deepest(t - 1, x, rows)
            if r is None or r[2] <= EPS * (1 + abs(r[1])): OKP.add((t - 1, x)); break
            SH[t - 1].append((r[0], r[1] - 1e-9 * (1 + abs(r[1]))))
        if b is None or v < b[0]: b = (v, mul(A[t, k], x))
    return b
T3 = lambda t, k, d: (A[t, k][0][0] * d[0] + A[t, k][1][0] * d[1], A[t, k][0][1] * d[0] + A[t, k][1][1] * d[1])
def deepest(t, w, rows):  # max_d min_{p ∈ 和集合} d·(p − w)、|d|∞ ≤ 1。頂点を足しながら解く
    S = exact if SH is not None else sup; V = [S(t, d, rows)[1] for d in ((1.0, 0.0), (0.0, 1.0), (1.0, 1.0))]
    for _ in range(50):
        cnt[1] += 1; g = highspy.Highs(); g.setOptionValue("output_flag", False); g.addVar(-1.0, 1.0); g.addVar(-1.0, 1.0); g.addVar(-K, 1e6); g.changeColCost(2, -1.0)
        for p in V: g.addRow(-K, 0.0, 3, [0, 1, 2], [w[0] - p[0], w[1] - p[1], 1.0])
        g.run(); x = g.getSolution().col_value; d, th = (x[0], x[1]), x[2]
        if th <= 1e-7: return None
        v, p = S(t, d, rows); r = v - d[0] * w[0] - d[1] * w[1]
        if r >= th - 1e-7 * max(1, th): return (d, v, r) if r > 1e-7 else None
        V.append(p)
def run(mode):
    global cnt, SH, OKP; cnt = [0, 0]; SH, OKP = ({t: [] for t in range(31)} if mode == 'c' else None), set(); h, C = load(); rows = {t: [] for t in range(31)}; t0 = time.time(); N = 0
    for t in range(1, 31):
        h.changeColBounds(C[f"x({t},1)"], LB[1][t][0], UB[t][0]); h.changeColBounds(C[f"x({t},2)"], LB[1][t][1], UB[t][1])
        if t < 30:
            for k in (1, 2, 3):
                for j in (1, 2): v, z = C[f"v({t + 1},{k},{j})"], C[f"z({t + 1},{k})"]; h.addRow(0.0, K, 2, [v, z], [1.0, -LB[1][t][j - 1]]); h.addRow(-K, 0.0, 2, [v, z], [1.0, -UB[t][j - 1]])
    print(f"\n### {mode}\n\n| 回 | LP の下界 | 足した行 (合計) | 場合ごとの小さい LP | 向きの LP | 秒 (Python) |\n|---|---|---|---|---|---|"); o, X, _ = solve(h); print(f"| 0 | {o:.6f} | 0 | 0 | 0 | 0 |")
    W = {30: [(1.0, 1.0)]}
    if mode == "b":
        for t in range(29, 0, -1):  # 同じ向き (1e-3 の差まで) はまとめる
            q = {}
            for d in W[t + 1]:
                for k in range(3): e = T3(t + 1, k, d); m = max(map(abs, e)); e = (e[0] / m, e[1] / m); q.setdefault((round(e[0], 3), round(e[1], 3)), e)
            W[t] = list(q.values())
        print("(候補の向きの数、時刻 29・25・20・10・1:", [len(W[t]) for t in (29, 25, 20, 10, 1)], ")")
    for it in range(1, 61):
        add_n = 0
        for t in range(1, 30):
            w = {k: (X[C[f"z({t + 1},{k})"]], X[C[f"v({t + 1},{k},1)"]], X[C[f"v({t + 1},{k},2)"]]) for k in (1, 2, 3)}; new = []
            if mode != "b":
                for k, (z, a, b) in w.items():
                    if z > 1e-6 and not any(d[0] * a + d[1] * b < s * z - 1e-7 for d, s in new):
                        r = deepest(t, (a / z, b / z), rows)
                        if r: new.append(r[:2])
            else:
                c = sorted(((max(s * z - d[0] * a - d[1] * b for z, a, b in w.values()), d, s) for d in W[t] for s in [sup(t, d, rows)[0]]), reverse=True)
                for dep, d, s in c:  # 深い順。もう切った点は数えない
                    left = {k: v for k, v in w.items() if all(e[0] * v[1] + e[1] * v[2] >= u * v[0] - 1e-7 for e, u in new)}
                    if not left: break
                    if max(s * z - d[0] * a - d[1] * b for z, a, b in left.values()) > 1e-7: new.append((d, s))
            for d, s in new: s -= 1e-9 * (1 + abs(s)); rows[t].append((d, s)); add(h, C, t, d, s); add_n += 1
        N += add_n
        if not add_n: break
        o1, X, _ = solve(h); print(f"| {it} | {o1:.6f} | {N * 4} | {cnt[0]} | {cnt[1]} | {time.time() - t0:.1f} |", flush=True)
        if o1 > 1.265277 * (1 - 1e-5): break
        o = o1
for m in MODES or ("a", "b", "c"): run(m)
if SH: print("\n影の行の数 (時刻ごと):", [len(SH[t]) for t in range(30)])
