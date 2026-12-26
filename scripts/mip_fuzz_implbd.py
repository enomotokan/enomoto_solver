"""係数 1e4〜1e6 の implied bound (0-1 列 y を 1 にすると連続列 x の下限・上限が大きく動く) を持つ小さい MIP の fuzz。比べ方は scripts/mip_fuzz_bigm.py と同じ。
使い方: python3 scripts/mip_fuzz_implbd.py 件数 [開始シード]
- 仕事 i の型の選び Σ_j y_ij = 1 (か ≥ 1)、終わり e_i ≥ s_i + D_ij − M(1 − y_ij)、順序 s_i ≥ e_j − M(1 − z)、最大 T ≥ e_i。D は 2e4〜1e6。
  始まり s_i の列があるので係数の強化では e_i ≥ D_ij y_ij にならず、含意 (y_ij = 1 なら e_i ≥ D_ij) はプロービングのカットでだけ LP に入る
- 小さい単位の列 (0〜10) も混ぜる
試作 ENOMOTO_MIP_IMPLBD_RAW (analysis/viagg_20261226) の確かめ用。カットが入ったかは ENOMOTO_MIP_LOG=1 の IMPLBD_RAW の行で分かる"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mip_fuzz_bigm as fb  # noqa: E402
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []

    def var(l, u, cost, integ):
        lo.append(float(l)); up.append(float(u)); c.append(float(cost)); it.append(integ)
        return len(lo) - 1

    def row(r, l, u):
        if g.random() < 0.5:
            r, l, u = [(j, -v) for j, v in r], -u, -l
        rows.append(r); rl.append(l); ru.append(u)
    big = 10.0 ** g.uniform(4.3, 6)
    H = round(big * g.uniform(2, 5))
    T = var(0, 2 * H, g.choice([1, 0.01, 3]), False)
    n, k = g.randint(2, 6), g.randint(2, 4)
    s, e, y = [], [], []
    frac, tight = g.random() < 0.4, g.random() < 0.3
    for i in range(n):
        s.append(var(0, H, g.choice([0, 0, 0.01, 0.5]), False)); e.append(var(0, H, g.choice([0, 0.01, 1]), False))
        row([(e[i], 1.0), (s[i], -1.0)], 0.0, inf); row([(T, 1.0), (e[i], -1.0)], 0.0, inf)
        y.append([var(0, 1, g.choice([0, g.randint(-5, 5), round(big * g.uniform(0, 0.3))]), True) for _ in range(k)])
        row([(v, 1.0) for v in y[i]], 1.0, 1.0 if g.random() < 0.7 else inf)
        for v in y[i]:
            D = big * g.uniform(0.2, 1)
            D = D if frac else float(round(D))
            M = float(H) if tight else H * g.choice([1.0, 1.5, 4.0])
            M = max(M, D)
            if g.random() < 0.85:
                # e_i ≥ s_i + D − (M + D)(1 − y)
                row([(e[i], 1.0), (s[i], -1.0), (v, -(M + D))], -M, inf)
            else:
                # e_i ≤ H − D + H (1 − y)
                row([(e[i], 1.0), (v, float(H))], -inf, 2.0 * H - D)
    for i in range(n):
        for j in range(i):
            if g.random() < 0.3:
                # 順序: s_i ≥ e_j − M(1 − z)、s_j ≥ e_i − M z
                z = var(0, 1, 0, True); M = H * g.choice([1.0, 2.0])
                row([(s[i], 1.0), (e[j], -1.0), (z, -M)], -M, inf); row([(s[j], 1.0), (e[i], -1.0), (z, M)], 0.0, inf)
            elif g.random() < 0.2:
                row([(s[i], 1.0), (e[j], -1.0)], 0.0, inf)
            if g.random() < 0.3:
                row([(g.choice(y[i]), 1.0), (g.choice(y[j]), 1.0)], -inf, 1.0)
    if g.random() < 0.5:
        # 小さい単位の列: 選びの数に縛られる
        w = var(0, 10, -g.randint(1, 5), g.random() < 0.5)
        row([(w, 1.0)] + [(v, -float(g.randint(1, 5))) for t in y for v in t if g.random() < 0.6], -inf, 1.0)
    return lo, up, c, it, rows, rl, ru


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad, ref, t0, stats = 0, 0, time.time(), {}
    for seed in range(start, start + N):
        lp = gen(seed); st, obj, _ = fb.highs(lp)
        want = {"Optimal": "optimal", "Infeasible": "infeasible"}.get(st, st)
        stats[want] = stats.get(want, 0) + 1
        if want not in ("optimal", "infeasible"):
            continue
        print("solve", seed, file=sys.stderr, flush=True)
        os_, oo, ox = fb.ours(lp)
        if os_ == want and (want != "optimal" or (abs(oo - obj) <= 2e-6 * (1 + abs(obj)) and fb.viol(lp, ox)[0] <= 1e-6)):
            continue
        s2, o2, x2 = fb.highs(lp, True)
        # 当方の解が実行可能で値が HiGHS 以下 → 参照の誤り
        if os_ == "optimal" and ox and fb.viol(lp, ox)[0] <= 1e-6 and (s2 != "Optimal" or oo <= o2 + 2e-6 * (1 + abs(o2))):
            ref += 1
            continue
        if s2 != st:
            ref += 1
            continue
        bad += 1
        print("seed", seed, "want", want, obj, "strict", o2, "ours", os_, oo, "viol", fb.viol(lp, ox)[0] if ox else None, flush=True)
    print("bad", bad, "of", N, "ref_bad", ref, stats, "time %.1f" % (time.time() - t0))
