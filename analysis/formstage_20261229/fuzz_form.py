"""FORMSTAGE の段 (クリーク・変数の上限) がよく動く小さい MIP の fuzz。比べ方は scripts/mip_fuzz_bigm.py と同じ (HiGHS の 2 通りの解を元の行で確かめる)。
使い方: python3 fuzz_form.py 件数 [開始シード]   (段が動いた件数は ENOMOTO_MIP_LOG=1 の FORMSTAGE の行で数える)
- 0-1 列 FZ_SIZE (既定 14〜30) 本に対の衝突 (辺の行、ナップサック) を密に張る → クリーク
- 連続・整数の列 x_j に、和の行 Σ x ≤ u y (何本もの x を 1 つの y で縛る) と、選びの和 Σ y = 1 ごとの下限 → 変数の上限 (IBAGG・implied bound)
- つなぐ行 (需要・容量) で LP の解を小数にする"""
import os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import mip_fuzz_bigm as fb  # noqa: E402
inf = float("inf"); SZ = tuple(map(int, os.environ.get("FZ_SIZE", "14,30").split(",")))


def gen(seed):
    g = random.Random(seed); lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []

    def var(l, u, cost, integ):
        lo.append(float(l)); up.append(float(u)); c.append(float(cost)); it.append(integ); return len(lo) - 1

    def row(r, l, u):
        if g.random() < 0.3: r, l, u = [(j, -v) for j, v in r], -u, -l
        rows.append(r); rl.append(float(l)); ru.append(float(u))
    n = g.randint(*SZ); B = [var(0, 1, -g.randint(1, 30), True) for _ in range(n)]
    dens = g.uniform(0.6, 2) * 8 / n
    for i in range(n):
        for j in range(i):
            if g.random() < dens: row([(B[i], 1.0), (B[j], 1.0)], -inf, 1)
    for _ in range(g.randint(1, 4)):
        s = g.sample(B, g.randint(4, 10)); a = [g.randint(2, 20) for _ in s]
        row([(v, float(w)) for v, w in zip(s, a)], -inf, round(sum(a) * g.uniform(0.3, 0.6)))
    m = g.randint(0, SZ[1] // 6); X = []
    if m:
        Y = [var(0, 1, g.randint(3, 40), True) for _ in range(m)]
        for k in range(m):
            x = [var(0, g.choice([10, 20, 50]) if g.random() < 0.6 else inf, g.uniform(0, 2), g.random() < 0.2) for _ in range(g.randint(1, 5))]
            U = g.randint(8, 60); row([(v, 1.0) for v in x] + [(Y[k], -float(U))], -inf, 0); X.append(x)
            if g.random() < 0.4: row([(x[0], 1.0), (Y[k], -float(g.randint(3, U)))], -inf, 0)
            if g.random() < 0.4: row([(x[-1], 1.0), (B[g.randrange(n)], -float(g.randint(1, 8)))], 0, inf)
        al = [v for x in X for v in x]
        for _ in range(g.randint(1, 4)):
            s = g.sample(al, g.randint(1, len(al))); row([(v, 1.0) for v in s] + [(v, float(g.randint(-4, 4))) for v in g.sample(B, 3)], g.randint(2, 25), inf)
        if m > 1 and g.random() < 0.4: row([(y, 1.0) for y in Y], -inf, g.randint(1, m))
    return lo, up, c, it, rows, rl, ru


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = ref = 0; st = {}; t0 = time.time()
    for seed in range(start, start + N):
        lp = gen(seed); print("solve", seed, file=sys.stderr, flush=True); os_, oo, ox = fb.ours(lp)
        H = [fb.highs(lp), fb.highs(lp, True)]; hv = [v for v in (fb.viol(lp, h[2]) for h in H if h[2]) if v[0] <= 1e-6]
        best = min((v[1] for v in hv), default=None); st[os_] = st.get(os_, 0) + 1; ov = fb.viol(lp, ox) if ox else None
        no = all(h[0] == "Infeasible" for h in H)
        if os_ not in ("optimal", "infeasible") or (ov and ov[0] > 1e-6) or (best is not None and (os_ != "optimal" or ov[1] > best + 1e-6 * (1 + abs(best)))):
            bad += 1; print("seed", seed, [h[:2] for h in H], best, "ours", os_, oo, ov, flush=True)
        elif (os_ == "optimal") == no or (best is not None and abs(ov[1] - best) > 1e-6 * (1 + abs(best))): ref += 1; print("ref seed", seed, [h[:2] for h in H], "ours", os_, oo, ov)
    print("bad", bad, "of", N, st, "ref_bad", ref, "time %.1f" % (time.time() - t0))
