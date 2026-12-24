"""連続列の部分が打ち消し合う行の対を必ず含む乱数の問題で、MIP の結果を HiGHS と比べる (analysis/pairrow_20261225、試作 PAIRROW の検査用)。

使い方: python3 scripts/mip_fuzz_pairrow.py 件数 [開始シード]
- 連続列 x (境界あり・片側なし・なし) と、その 1〜3 列の一次式 C を何本か作る。同じ C に、倍率 (±1、±2、1/3、0.1 など) をかけた行を 2〜5 本書く:
  `lo ≤ t (C + Σ a_j y_j) ≤ up`。y_j は 0-1 (1〜3 本)、まれに一般整数。右辺は境目 (ちょうど整数・許容の近く) も選ぶ。
- 決め打ちの点 (x0, y0) を通すので 8 割は実行可能。残りは右辺をずらす。
- 0-1 列は行の間で使い回し、0-1 だけの行 (y1 + y2 ≥ 1 など) も混ぜる。順序の 2 行 (y1 + y2 = 1 になる形) も必ず 1 組入れる。
比べ方は mip_fuzz_bigm.py と同じ (HiGHS を 2 通りで解き、確かめた解のどれかより悪い・破れている・実行可能を実行不能と言うなら bad)。
"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mip_fuzz_bigm import highs, ours, viol

inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    nx, nb = g.randint(2, 5), g.randint(3, 9)
    lo, up, c, it, x0 = [], [], [], [], []
    frac = g.random() < 0.4
    for _ in range(nx):
        a, b = float(g.randint(-10, 5)), float(g.randint(6, 40))
        k = g.random()
        lo.append(-inf if k < 0.1 else a); up.append(inf if 0.05 < k < 0.3 else b); c.append(float(g.randint(-3, 5))); it.append(False)
        x0.append(round(g.uniform(a, b), 1) if frac else float(g.randint(int(a), int(b))))
    for _ in range(nb):
        gi = g.random() < 0.08
        lo.append(0.0); up.append(3.0 if gi else 1.0); c.append(float(g.randint(-9, 9))); it.append(True); x0.append(float(g.randint(0, 3 if gi else 1)))
    n = nx + nb
    rows, rlo, rup = [], [], []

    def add(r, l, u):
        rows.append([(j, v) for j, v in r if v != 0.0]); rlo.append(l); rup.append(u)

    val = lambda r: sum(v * x0[j] for j, v in r)
    for _ in range(g.randint(1, 3)):
        cs = g.sample(range(nx), g.randint(1, min(3, nx)))
        C = [(j, float(g.choice([1, -1, 1, -1, 2, 3, 0.5]))) for j in cs]
        M = g.choice([5.0, 20.0, 60.0, 1000.0, 8000.0])
        for _ in range(g.randint(2, 5)):
            ys = g.sample(range(nx, n), min(nb, g.choice([1, 1, 1, 2, 3])))
            I = [(j, g.choice([-1, 1]) * (M if g.random() < 0.7 else float(g.randint(1, 30)))) for j in ys]
            t = g.choice([1.0, -1.0, 1.0, -1.0, 2.0, -3.0, 1 / 3, -0.1])
            v = val(C + I)
            w = [g.choice([0.0, 1e-7, 1.0, 5.0, float(g.randint(0, 40)), M / 2, M]) for _ in range(2)]
            l = v - w[0] if g.random() < 0.6 else -inf
            u = v + w[1] if g.random() < 0.6 or l == -inf else inf
            if g.random() < 0.05:
                d = g.choice([-1, 1]) * g.choice([1.0, 5.0, M]); l += d; u += d
            l, u = l * t, u * t
            add([(j, a * t) for j, a in C + I], min(l, u), max(l, u))
    # 順序の 2 行: s_i − s_j の差を挟む
    i, j = g.sample(range(nx), 2)
    y1, y2 = g.sample(range(nx, n), 2)
    if up[y1] == 1.0 and up[y2] == 1.0:
        M = g.choice([100.0, 1000.0, 8000.0]); p, q = float(g.randint(0, 5)), float(g.randint(1, 5))
        x0[y1] = 1.0 if x0[i] - x0[j] >= p else 0.0; x0[y2] = 1.0 - x0[y1]
        # y1 = 1 なら x_i − x_j ≥ p、y2 = 1 なら x_j − x_i ≥ q。幅つきの行は 0 の側も挟む
        wide = g.random() < 0.7
        add([(i, 1.0), (j, -1.0), (y1, -M)], p - M, -q if wide else inf)
        add([(j, 1.0), (i, -1.0), (y2, -M)], q - M, -p if wide else inf)
    for _ in range(g.randint(0, 3)):
        ys = g.sample(range(nx, n), min(nb, g.randint(2, 4))); r = [(k, float(g.choice([1, 1, -1, 2]))) for k in ys]
        v = val(r)
        add(r, v if g.random() < 0.6 else -inf, v + g.randint(0, 1))
    # 目的が下に抜けないように、境界のない列は軽い行で挟む
    for k in range(nx):
        if lo[k] == -inf or up[k] == inf:
            add([(k, 1.0), (nx, 1.0)], -60.0 if lo[k] == -inf else -inf, 90.0 if up[k] == inf else inf)
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = refbad = 0; t0 = time.time(); stats = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        H = [highs(lp), highs(lp, True)]; os_, oo, ox = ours(lp)
        k = {"Optimal": "optimal", "Infeasible": "infeasible"}.get(H[0][0], H[0][0]); stats[k] = stats.get(k, 0) + 1
        agree = lambda h: {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h[0], h[0]) == os_ and (os_ != "optimal" or abs(h[1] - oo) <= 1e-6 * (1 + abs(h[1])))
        ov = viol(lp, ox) if ox else None
        if (agree(H[0]) or agree(H[1])) and (ov is None or ov[0] <= 1e-6):
            continue
        hv = [v for v in (viol(lp, h[2]) for h in H if h[2]) if v[0] <= 1e-6]
        best = min((v[1] for v in hv), default=None)
        if (ov is not None and ov[0] > 1e-6) or (best is not None and (os_ != "optimal" or ov[1] > best + 1e-6 * (1 + abs(best)))):
            bad += 1
            if bad <= 10:
                print("seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
        else:
            refbad += 1
            if refbad <= 5:
                print("ref seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
    print("bad", bad, "of", N, stats, "ref_bad", refbad, "time %.1f" % (time.time() - t0))
