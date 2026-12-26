"""係数の末尾の桁がずれた x <= y の行・鎖・詰め込みの形 (VUBAGG の誤答、試作 CLQUNIT) の乱数生成で、MIP の結果を HiGHS と比べる (比べ方は scripts/mip_fuzz_bigm.py と同じ)。
使い方: python3 scripts/mip_fuzz_unitcoef.py 件数 [開始シード]
- 0-1 の x_{g,j}・y_j。割り当て Σ_j x_{g,j} = 1 (か ≥ 1)、鎖 y_{j+1} ≤ y_j (たまに切れる)、x_{g,j} ≤ y_j を s x − t y ≤ 0 (s は 1/15・0.3 などの半端な数、
  t = s か s の数倍 (係数の強化で縮む)、末尾の桁だけずらすこともある)、詰め込み Σ_g x_{g,j} ≤ 1、容量の行 Σ w x ≤ c y_j
- 係数の大きさが揃った半端な数の行 (Σ ±s x ≤ s k + 端数、一般整数の列や範囲の大きい列を混ぜる)、否定の文字の行"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mip_fuzz_bigm as fb  # noqa: E402
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []

    def var(l, u, cost, integ):
        lo.append(l); up.append(u); c.append(cost); it.append(integ)
        return len(lo) - 1

    def row(r, l, u):
        if g.random() < 0.3:
            r, l, u = [(j, -a) for j, a in r], -u, -l
        rows.append(r); rlo.append(l); rup.append(u)

    J, G = g.randint(2, 5), g.randint(2, 6)
    y = [var(0, 1, g.randint(1, 9), True) for _ in range(J)]
    x = [[var(0, 1, g.randint(-5, 5), True) for _ in range(J)] for _ in range(G)]
    S = [1 / 15, 0.3, 1 / 7, 0.025, 0.7, 1.0, 3.0]
    for r in x:
        row([(j, 1.0) for j in r], 1.0, 1.0 if g.random() < 0.7 else inf)
    for j in range(J - 1):
        if g.random() < 0.85:
            row([(y[j + 1], 1.0), (y[j], -1.0)], -inf, 0.0)
    for j in range(J):
        for r in x:
            if g.random() < 0.85:
                s = g.choice(S)
                t = s * g.choice([1, 1, 2, 5]) + g.choice([0, 0, 1e-17, -1e-17])
                row([(r[j], s), (y[j], -t)], -inf, 0.0)
        if g.random() < 0.6:
            k = g.sample(range(G), g.randint(2, G))
            row([(x[q][j], 1.0) for q in k], -inf, 1.0)
        if g.random() < 0.5:
            w = [g.randint(1, 4) for _ in range(G)]
            cap = g.randint(3, 8)
            row([(x[q][j], float(w[q])) for q in range(G)] + [(y[j], -float(cap))], -inf, 0.0)
    ints = [var(g.randint(-3, 0), g.choice([2, 5, 1e6]), g.randint(-3, 3), True) for _ in range(g.randint(0, 2))]
    for z in ints:  # 有界にする
        row([(z, 1.0), (y[0], -2.0)], -4.0, float(g.randint(2, 9)))
    pool = y + [j for r in x for j in r] + ints
    for _ in range(g.randint(1, 4)):
        s = g.choice(S)
        js = g.sample(pool, g.randint(2, min(5, len(pool))))
        r = [(j, s * g.choice([1, -1])) for j in js]
        k = g.randint(0, 2) - sum(a < 0 for _, a in r) * (g.random() < 0.5)
        row(r, -inf, s * k + g.choice([0, 0, 0.5 * s, 0.9 * s]))
    return lo, up, c, it, rows, rlo, rup


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0; refbad = 0; t0 = time.time(); stats = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        H = [fb.highs(lp), fb.highs(lp, True)]; os_, oo, ox = fb.ours(lp)
        hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(H[0][0], H[0][0])
        stats[hmap] = stats.get(hmap, 0) + 1
        agree = lambda h: {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h[0], h[0]) == os_ and (os_ != "optimal" or abs(h[1] - oo) <= 1e-6 * (1 + abs(h[1])))
        if agree(H[0]) or agree(H[1]):
            continue
        hv = [fb.viol(lp, h[2]) for h in H if h[2]]
        hv = [v for v in hv if v[0] <= 1e-6]
        best = min((v[1] for v in hv), default=None)
        ov = fb.viol(lp, ox) if ox else None
        if (ov is not None and ov[0] > 1e-6) or (best is not None and (os_ != "optimal" or ov[1] > best + 1e-6 * (1 + abs(best)))):
            bad += 1
            if bad <= 10:
                print("seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
        else:
            refbad += 1
            if refbad <= 5:
                print("ref seed", seed, "highs", [(h[0], h[1]) for h in H], "verified best", best, "ours", os_, oo, "viol", ov)
    print("bad", bad, "of", N, stats, "ref_bad", refbad, "time %.1f" % (time.time() - t0))
