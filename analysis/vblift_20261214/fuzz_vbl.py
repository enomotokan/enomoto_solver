"""試作 VBLIFT (ENOMOTO_MIP_VBLIFT) の形 (neos-4532248-waihi 型) の乱数生成で、MIP の結果を HiGHS と比べる。

使い方: python3 analysis/vblift_20261214/fuzz_vbl.py 件数 [開始シード]
- 組 g ごとに 0-1 の y_g と 0-1 の x_{g,i}。y_g と x の関係は、等式 y_g = Σ x_{g,i}・Σ x_{g,i} ≤ y_g・2 本の行 x ≤ y_g のどれか。
- 連続の z (下限 0、まれに整数・負の下限) と、大 M の行 z − M y_h − c x ≥ −M (h は x の組か別の組)。M は c 以上の乱数。
  余りの項 (連続か 0-1 の w) を入れた行も混ぜる (持ち上げの条件が成り立たない形)。
- 仕事 t ごとにどれかの x を 1 にする (Σ x = 1 か ≥ 1)、y の数の上限。目的は z と小さな費用。
比べ方・誤りの数え方は scripts/mip_fuzz_bigm.py と同じ (HiGHS の既定と前処理なし・許容 1e-9、確かめた解より悪い・破れている・実行不能と言ったものが bad)。
"""
import os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
import mip_fuzz_bigm as fb  # noqa: E402

inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    G = g.randint(2, 5)
    lo, up, c, it = [], [], [], []
    rows, rlo, rup = [], [], []

    def var(l, u, cost, integ):
        lo.append(l); up.append(u); c.append(cost); it.append(integ)
        return len(lo) - 1

    nz = 1 if g.random() < 0.8 else 2
    Zs = []
    for _ in range(nz):
        zint = g.random() < 0.15
        zl = 0.0 if g.random() < 0.8 else -float(g.randint(1, 5))
        Zs.append(var(zl, inf, 1.0, zint))
    Y, X = [], []
    for gi in range(G):
        y = var(0.0, 1.0, round(g.uniform(-1, 2), 1), True)
        Y.append(y)
        k = g.randint(1, 4)
        xs = [var(0.0, 1.0, round(g.uniform(-1, 1), 1), True) for _ in range(k)]
        X.append(xs)
        form = g.choice(["eq", "le", "pair"])
        if form == "eq":
            rows.append([(y, -1.0)] + [(x, 1.0) for x in xs]); rlo.append(0.0); rup.append(0.0)
        elif form == "le":
            rows.append([(y, -1.0)] + [(x, 1.0) for x in xs]); rlo.append(-inf); rup.append(0.0)
        else:
            for x in xs:
                if g.random() < 0.5:
                    rows.append([(x, 1.0), (y, -1.0)]); rlo.append(-inf); rup.append(0.0)
                else:
                    rows.append([(y, 1.0), (x, -1.0)]); rlo.append(0.0); rup.append(inf)
    allx = [x for xs in X for x in xs]
    # 大 M の行
    for gi in range(G):
        for x in X[gi]:
            for z in Zs:
                if g.random() < 0.2:
                    continue
                h = gi if g.random() < 0.6 else g.randrange(G)
                cc = float(g.randint(1, 30)) if g.random() < 0.7 else round(g.uniform(1, 30), 1)
                M = cc * g.uniform(1.0, 5.0) if g.random() < 0.7 else cc
                M = round(M, 1)
                r = [(z, 1.0), (Y[h], -M), (x, -cc)]
                rhs = -M
                if g.random() < 0.15:
                    # 余りの項 w (z を緩める向きか締める向き)
                    w = var(0.0, float(g.randint(1, 3)), 0.0, g.random() < 0.5)
                    r.append((w, g.choice([-1.0, 1.0]) * g.randint(1, 5)))
                if g.random() < 0.5:
                    rows.append(r); rlo.append(rhs); rup.append(inf)
                else:
                    rows.append([(j, -a) for j, a in r]); rlo.append(-inf); rup.append(-rhs)
    # 仕事: どれかの x を 1 に
    T = g.randint(1, 4)
    for _ in range(T):
        S = g.sample(allx, min(len(allx), g.randint(1, 4)))
        if g.random() < 0.7:
            rows.append([(x, 1.0) for x in S]); rlo.append(1.0); rup.append(1.0)
        else:
            rows.append([(x, 1.0) for x in S]); rlo.append(1.0); rup.append(inf)
    if g.random() < 0.5:
        rows.append([(y, 1.0) for y in Y]); rlo.append(-inf); rup.append(float(g.randint(1, G)))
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
