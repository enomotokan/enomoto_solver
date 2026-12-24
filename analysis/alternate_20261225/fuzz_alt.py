"""ALTROOT の fuzz: 根で閉じず木が数十〜数百ノードになる大きさの問題を作り、HiGHS の最適値と比べる。
python3 fuzz_alt.py 件数 [開始シード]。前の 15 本は木がほとんど開かず、根に戻る回数が合計 140 回しかなかったので足した。
形 4 つ: 多品目のロットサイジング (容量・段取り)、容量つきの施設配置、一般化割当、係数の乱れた一般の整数計画 (等式・負の下限・連続列つき)。
HiGHS が 60 秒で最適と言わなければ数えない (skip)。目的値が合わなければ bad。
"""
import random, sys, time, pathlib
src = (pathlib.Path(__file__).resolve().parents[2] / "scripts/mip_fuzz_mcf.py").read_text()
exec(src[src.index("import os, random"):src.index("def gen(seed)")] + src[src.index("def highs(lp)"):src.index("N = int(sys.argv[1])")].replace('h.setOptionValue("mip_rel_gap", 1e-9)', 'h.setOptionValue("mip_rel_gap", 1e-9); h.setOptionValue("time_limit", 60.0); h.setOptionValue("threads", 1)'))


class B:
    def __init__(s): s.lo, s.up, s.c, s.it, s.rows, s.rl, s.ru = [], [], [], [], [], [], []
    def v(s, l, u, c, i): s.lo.append(float(l)); s.up.append(float(u)); s.c.append(float(c)); s.it.append(i); return len(s.lo) - 1
    def r(s, row, l, u): s.rows.append([(j, float(a)) for j, a in row]); s.rl.append(float(l)); s.ru.append(float(u))
    def out(s): return s.lo, s.up, s.c, s.it, s.rows, s.rl, s.ru


def gen(seed):
    g = random.Random(seed); b = B(); kind = seed % 4
    if kind == 0:
        I, T = g.randint(4, 6), g.randint(9, 12); dem = [[g.choice([0, g.randint(5, 40)]) for _ in range(T)] for _ in range(I)]
        cap = 1.25 * sum(map(sum, dem)) / T + 15
        x = [[b.v(0, inf, g.randint(1, 4), False) for _ in range(T)] for _ in range(I)]; y = [[b.v(0, 1, g.randint(40, 120), True) for _ in range(T)] for _ in range(I)]
        st = [[b.v(0, inf, g.randint(1, 4), False) for _ in range(T)] for _ in range(I)]; bo = [[b.v(0, inf, 60, False) for _ in range(T)] for _ in range(I)]
        for i in range(I):
            for t in range(T):
                b.r([(x[i][t], 1), (st[i][t], -1), (bo[i][t], 1)] + ([(st[i][t - 1], 1)] if t else []), dem[i][t], dem[i][t]); b.r([(x[i][t], 1), (y[i][t], -cap)], -inf, 0)
        for t in range(T): b.r([(x[i][t], 1) for i in range(I)] + [(y[i][t], g.randint(3, 9)) for i in range(I)], -inf, cap)
    elif kind == 1:
        F, C = g.randint(14, 18), g.randint(24, 34); d = [g.randint(5, 35) for _ in range(C)]; cap = [g.randint(40, 110) for _ in range(F)]
        while sum(cap) < 2 * sum(d): cap = [k + 10 for k in cap]
        y = [b.v(0, 1, g.randint(100, 300), True) for _ in range(F)]; x = [[b.v(0, 1, d[c] * g.uniform(0.5, 3), False) for c in range(C)] for _ in range(F)]
        for c in range(C): b.r([(x[f][c], 1) for f in range(F)], 1, 1)
        for f in range(F): b.r([(x[f][c], d[c]) for c in range(C)] + [(y[f], -cap[f])], -inf, 0)
    elif kind == 2:
        A, J = g.randint(4, 6), g.randint(16, 24); w = [[g.randint(5, 25) for _ in range(J)] for _ in range(A)]
        x = [[b.v(0, 1, 111 - 4 * w[a][j] + g.randint(-10, 10), True) for j in range(J)] for a in range(A)]
        for j in range(J): b.r([(x[a][j], 1) for a in range(A)], 1, 1)
        for a in range(A): b.r([(x[a][j], w[a][j]) for j in range(J)], -inf, int(0.85 * sum(w[a]) / A))
    else:
        n, m = g.randint(30, 45), g.randint(12, 20); x0 = []
        for _ in range(n):
            i = g.random() < 0.75; l = g.choice([0, 0, -3]); u = l + g.choice([1, 1, 4, 9]); b.v(l, u, g.randint(-20, 20), i); x0.append(g.randint(l, u))
        for k in range(m):
            row = [(j, g.choice([1, -1]) * g.randint(1, 30)) for j in g.sample(range(n), g.randint(5, 12))]; a = sum(c * x0[j] for j, c in row)
            if k < 2: b.v(0, inf, 5, False); row.append((len(b.lo) - 1, 1)); x0.append(0); b.r(row, a, a)
            else: b.r(row, -inf, a + g.randint(0, 6))
    return b.out()


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = skip = 0; t0 = time.time(); stats = {}
for seed in range(start, start + N):
    print("FUZZ seed", seed, file=sys.stderr, flush=True)
    lp = gen(seed); hs, ho = highs(lp)
    if hs not in ("Optimal", "Infeasible"): skip += 1; continue
    st, oo = ours(lp); stats[st] = stats.get(st, 0) + 1
    if st != hs.lower() or (st == "optimal" and abs(ho - oo) > 1e-6 * (1 + abs(ho))):
        bad += 1; print("seed", seed, "highs", hs, ho, "ours", st, oo, flush=True)
print("bad", bad, "of", N, "skip", skip, stats, "time %.1f" % (time.time() - t0))
