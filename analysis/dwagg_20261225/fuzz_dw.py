"""DWBOUND の fuzz: 同じ形のブロックが並ぶ小さい乱数の問題を作り、HiGHS の答えと比べる。python3 fuzz_dw.py 件数 [開始シード]
環境変数で ENOMOTO_MIP_DWBOUND=1x などを渡す (スレッド数は ENOMOTO_MIP_THREADS)。
ブロック: ナップサック 1〜3 本 + 個数の行。つなぐ行: 集合分割・被覆・個数、時々 小数の係数・連続の列・上限のない列 (極方向)・ブロックごとに違う費用・一般の整数。
開始シード 1000000 以上は gen2 (木に入りやすい形)。
3 割は右辺を無理にして実行不能にしやすくする。HiGHS が 15 秒で終わらなければ数えない。"""
import random, sys, time, pathlib
src = (pathlib.Path(__file__).resolve().parents[2] / "scripts/mip_fuzz_mcf.py").read_text()
exec(src[src.index("import os, random"):src.index("def gen(seed)")] + src[src.index("def highs(lp)"):src.index("N = int(sys.argv[1])")].replace('h.setOptionValue("mip_rel_gap", 1e-9)', 'h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("time_limit", 15.0); h.setOptionValue("threads", 1)'))


def gen2(seed):
    """木に入りやすい形: 0 = 費用 0 の詰め込み (ぎりぎり、実行不能が混じる)、1 = 上限のない整数の列を持つブロック (極方向)、2 = 複数の資源の一般化割当、3 = 0 に費用を足したもの"""
    g = random.Random(seed); lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []
    def v(l, u, co, i): lo.append(float(l)); up.append(float(u)); c.append(float(co)); it.append(i); return len(lo) - 1
    def r(row, l, u): rows.append([(j, float(a)) for j, a in row]); rl.append(float(l)); ru.append(float(u))
    kind = seed % 4
    if kind in (0, 3):
        K = g.randint(3, 5); C = [g.randint(90, 120), g.randint(90, 120)]; w = [[], []]
        n = g.randint(3 * K - 1, 3 * K + 2)
        for _ in range(n):
            for q in (0, 1): w[q].append(g.randint(15, 45))
        for q in (0, 1): C[q] = max(max(w[q]) * 2, int(sum(w[q]) / K * g.uniform(1.0, 1.06)) + 1)
        X = [[v(0, 1, 0 if kind == 0 else (3 + j % 5) * (1 + k % 2) , True) for j in range(n)] for k in range(K)]
        for k in range(K):
            for q in (0, 1): r([(X[k][j], w[q][j]) for j in range(n)], -inf, C[q])
            if g.random() < 2: r([(X[k][j], 1) for j in range(n)], 2, 4)
        for j in range(n): r([(X[k][j], 1) for k in range(K)], 1, 1)
    elif kind == 1:
        K, m, n = g.randint(3, 5), g.randint(2, 3), g.randint(4, 6); A = [[g.choice([0, 0, 1, 2, 3, 5]) for _ in range(n)] for _ in range(m)]; T = g.randint(1, 2)
        P = [[g.choice([0, 0, 1, 1, 2, 4]) for _ in range(n)] for _ in range(m)]; co = [g.randint(5, 25) for _ in range(n)]; f = g.randint(60, 200); X = []
        for k in range(K):
            x = [v(0, inf, co[j] * (1 + k % T) + k % T, True) for j in range(n)]; y = v(0, 1, f, True); s = [v(0, inf, 1 + a, a % 2 == 0) for a in range(m)]
            for a in range(m): r([(x[j], A[a][j]) for j in range(n) if A[a][j]] + [(s[a], -3), (y, -7)], -inf, 0)  # 資源は s を増やせばいくらでも
            r([(x[j], 1) for j in range(n)] + [(s[a], -1) for a in range(m)] + [(y, -4)], -inf, 0)
            X.append((x, y))
        for a in range(m): r([(x[j], P[a][j]) for x, _ in X for j in range(n) if P[a][j]] or [(X[0][0][0], 1)], g.randint(15, 70), inf)
        r([(y, 1) for _, y in X], 0, max(1, K // 2))
    else:
        A, J = g.randint(3, 5), g.randint(12, 18); T = g.randint(1, 2); slack = g.choice([1.02, 1.05, 1.1]); w = [[[g.randint(5, 25) for _ in range(J)] for _ in range(T)] for _ in range(2)]
        x = [[v(0, 1, 60 - w[0][a % T][j] - w[1][a % T][j] + (3 * (a % T)), True) for j in range(J)] for a in range(A)]
        for a in range(A):
            for q in (0, 1): r([(x[a][j], w[q][a % T][j]) for j in range(J)], -inf, int(slack * sum(map(sum, w[q])) / T / A))
        for j in range(J): r([(x[a][j], 1) for a in range(A)], 1, 1)
    return lo, up, c, it, rows, rl, ru


def gen(seed):
    if seed >= 1000000: return gen2(seed)
    g = random.Random(seed); lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []
    def v(l, u, co, i): lo.append(float(l)); up.append(float(u)); c.append(float(co)); it.append(i); return len(lo) - 1
    def r(row, l, u): rows.append([(j, float(a)) for j, a in row]); rl.append(float(l)); ru.append(float(u))
    K, n = g.randint(3, 6), g.randint(8, 16); T = g.randint(1, 2); mode = g.randrange(6); hard = g.random() < 0.3
    kn = []
    for _ in range(g.randint(1, 3)):
        w = [g.randint(5, 40) for _ in range(n)]; kn.append((w, int(sum(w) * g.uniform(0.25, 0.45)) + g.randint(0, 3)))
    card = g.randint(2, max(2, n // 2)); base = [g.randint(1, 30) for _ in range(n)]; frac = g.random() < 0.2; X = []
    for k in range(K):
        t = k % T
        co = [b * (1 + t) + (g.randint(-3, 3) if mode == 1 else 0) + (0.37 if frac else 0) for b in base]
        x = [v(0, 3 if mode == 2 and j % 4 == 0 else 1, co[j], True) for j in range(n)]
        y = v(0, 1, g.choice([20, 35]) if mode == 1 else 25, True)
        for w, b in kn: r([(x[j], w[j]) for j in range(n)] + [(y, -(b + 7 * t))], -inf, 0)
        r([(x[j], 1) for j in range(n)] + [(y, -card)], -inf, 0)
        z = []
        if mode == 3: z = [v(0, inf, g.choice([2]), g.random() < 2)]; r([(z[0], 1), (x[0], -3), (y, -1)], -2, inf)  # 上限のない列
        if mode == 4: z = [v(0, 5, 3, False)]; r([(z[0], 2), (x[1], -5), (x[2], 3)], -4, 6)
        X.append((x, y, z))
    zc = sum(1 for q in X if q[2])
    for j in range(n):
        row = [(X[k][0][j], 0.25 if frac and j % 5 == 0 else 1) for k in range(K)]
        if frac and j % 5 == 0: row.append((v(0, 1, 4, True), 0.75)); r(row, 0.75, inf)
        elif g.random() < 0.7: r(row, 1, 1)
        else: r(row, 1, inf)
    if zc: r([(q[2][0], 1) for q in X] + [(q[1], 1) for q in X], g.randint(2, 6), inf)
    if mode == 5: s = v(0, inf, 7, g.random() < 0.5); r([(q[1], 1) for q in X] + [(s, 1)], K - 1, inf)
    if hard: r([(q[1], 1) for q in X], -inf, max(1, K - 2))
    return lo, up, c, it, rows, rl, ru


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = skip = 0; t0 = time.time(); stats = {}
for seed in range(start, start + N):
    print("FUZZ seed", seed, file=sys.stderr, flush=True)
    lp = gen(seed); hs, ho = highs(lp)
    if hs not in ("Optimal", "Infeasible"): skip += 1; continue
    print("FUZZ true", seed, hs, repr(ho), file=sys.stderr, flush=True)  # lbchk.py が、渡した下界と比べる
    st, oo = ours(lp); stats[st] = stats.get(st, 0) + 1
    if st != hs.lower() or (st == "optimal" and abs(ho - oo) > 1e-6 * (1 + abs(ho))):
        bad += 1; print("seed", seed, "highs", hs, ho, "ours", st, oo, flush=True)
print("bad", bad, "of", N, "skip", skip, stats, "time %.1f" % (time.time() - t0))
