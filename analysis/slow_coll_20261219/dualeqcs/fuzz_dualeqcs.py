"""ENOMOTO_MIP_DUALEQ_CS の検査: 費用のある連続の列シングルトン z_i が 1 行 `z_i - Σ a x ≥ b` (や ≤ の向き) にだけ出る形の小さな MIP を
乱数で作り、HiGHS (mip_rel_gap 1e-9) と最適値を突き合わせる (判定・解く関数は analysis/objint_20261112/fuzz_objint.py のもの)。
係数はたいてい刻み (1・2・0.5・160・3) の倍数で、確率で刻みを壊す要素 (端数の係数、行に連続列、z が 2 行に出る、費用のある連続列を
足す) を混ぜる。z の境界は 0・-inf・有限の上限 (行が届かないことがある) から選ぶ。最大化も混ぜる。
使い方: ENOMOTO_MIP_DUALEQ_CS=1 python fuzz_dualeqcs.py 問題数 [開始seed]。出力の hit は列シングルトンの行を等式にした問題の数。"""
import os, random, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "objint_20261112"))
import fuzz_objint as fo  # noqa: E402
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    def var(l, u, integer):
        lo.append(l); up.append(u); c.append(0.0); it.append(integer); return len(lo) - 1
    brk = g.random() < 0.4
    st = g.choice([1.0, 2.0, 0.5, 160.0, 3.0])
    nx = g.randint(10, 28)
    gen_int = g.random() < 0.4
    xs = [var(0.0, float(g.randint(1, 3)) if gen_int else 1.0, True) for _ in range(nx)]
    if g.random() < 0.4:
        for j in xs:
            if g.random() < 0.3: c[j] = st * g.randint(-2, 3)
    nz = g.randint(1, 3)
    for _ in range(nz):
        zl = g.choice([0.0, 0.0, -inf, -5.0 * st])
        zu = g.choice([inf, inf, inf, st * g.randint(3, 30)])
        z = var(zl, zu, False)
        sup = g.sample(xs, g.randint(2, nx))
        r = [(j, st * g.randint(1, 8)) for j in sup]
        if brk and g.random() < 0.3: r[0] = (r[0][0], r[0][1] + 0.37)
        if brk and g.random() < 0.2:
            y = var(0.0, 4.0, False); r.append((y, 1.0))
        b = st * g.randint(-3, 3)
        cz = g.choice([1.0, 2.0, 0.5, 3.0])
        if g.random() < 0.5:  # z ≥ Σ a x + b、費用 +
            rows.append([(z, 1.0)] + [(j, -a) for j, a in r]); rlo.append(b); rup.append(inf); c[z] = cz
        else:  # z ≤ Σ a x + b、費用 −
            rows.append([(z, 1.0)] + [(j, -a) for j, a in r]); rlo.append(-inf); rup.append(b); c[z] = -cz
        if brk and g.random() < 0.2:  # z が 2 行目にも出る
            rows.append([(z, 1.0), (g.choice(xs), -st)]); rlo.append(-inf); rup.append(10 * st)
    if brk and g.random() < 0.3:  # 列シングルトンでない費用のある連続列
        w = var(0.0, 5.0, False); c[w] = 0.7
        rows.append([(w, 1.0), (g.choice(xs), -1.0)]); rlo.append(-inf); rup.append(2.0)
        rows.append([(w, 1.0), (g.choice(xs), 1.0)]); rlo.append(0.5); rup.append(inf)
    # 被覆・ナップサックの行 (自明でない解にする)
    for _ in range(g.randint(2, 6)):
        sup = g.sample(xs, g.randint(2, min(8, nx)))
        if g.random() < 0.5:
            rows.append([(j, 1.0) for j in sup]); rlo.append(float(g.randint(1, max(1, len(sup) - 1)))); rup.append(inf)
        else:
            w = [(j, float(g.randint(1, 9))) for j in sup]
            rows.append(w); rlo.append(-inf); rup.append(float(g.randint(2, max(2, int(sum(a for _, a in w))))))
    off = g.choice([0.0, 0.3, -2.0])
    sense = g.choice(["minimize", "minimize", "maximize"])
    if sense == "maximize": c = [-v for v in c]
    return (lo, up, c, it, rows, rlo, rup, off, sense)


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = hit = 0; t0 = time.time(); stt = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        hs, ho = fo.highs(lp); os_, oo, x = fo.ours(lp)
        if any(int(k) > 0 for k in re.findall(r"DUALEQ_CS=1: (\d+) rows", fo.LASTLOG[0])): hit += 1
        hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded", "Primal infeasible or unbounded": "unbounded"}.get(hs, hs)
        ok = (hmap == os_ or {hmap, os_} <= {"unbounded", "infeasible_or_unbounded", "infeasible"}) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
        if ok and x is not None:
            ok = fo.feasible(lp, x) and abs(sum(cc * v for cc, v in zip(lp[2], x)) + lp[7] - oo) <= 1e-6 * (1 + abs(oo))
        stt[os_] = stt.get(os_, 0) + 1
        if not ok:
            bad += 1
            if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
    print("bad", bad, "of", N, "status", stt, "hit", hit, "time %.1f" % (time.time() - t0))
