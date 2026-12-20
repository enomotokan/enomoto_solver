"""試作 ENOMOTO_MIP_OBJRAT (目的の係数を丸めた有理数とその誤差に分けて刻みを取る、README 4 節) の誤答の検査。
目的の係数が「分母の小さい有理数 a/b を k 桁で丸めた 10 進数」の小さな整数計画を乱数で作り、HiGHS (mip_rel_gap 1e-9) と最適値を突き合わせる。
形: 二値・小さな整数の列 20〜40 本、割り当て (等式) と、広く重ねたナップサック・被覆の行 (右辺は係数の和の 3〜6 割)。係数の分母は {3, 7, 9, 11, 13, 90, 150, 450} から 1〜3 個、
丸めの桁 k は 3〜10 (多くは 6〜10)。確率で整数の係数・ちょうどの 10 進数の係数・費用のある連続列 (試作は使わない形)・費用のある固定の列・目的値の定数・
最大化を混ぜる。判定と解き方は analysis/objint_20261112/fuzz_objint.py と同じ (highs・ours・feasible をそのまま使う)。
使い方: python fuzz_objrat.py 問題数 [開始seed]。ENOMOTO_MIP_OBJRAT は呼ぶ側で付ける (付けなければ既定の動きの検査)。"""
import os, random, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "objint_20261112"))
import fuzz_objint as fo  # noqa: E402

inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []

    def var(l, u, integer):
        lo.append(l); up.append(u); c.append(0.0); it.append(integer); return len(lo) - 1

    def row(r, l, u):
        rows.append(r); rlo.append(l); rup.append(u)

    n = g.randint(20, 40)
    X = [var(0.0, 1.0, True) if g.random() < 0.8 else var(float(g.choice([0, 0, -2])), float(g.choice([2, 3])), True) for _ in range(n)]
    dens = g.sample([3, 7, 9, 11, 13, 90, 150, 450], g.randint(1, 3))
    k = g.choice([3, 4] + [6, 7, 8, 9, 10] * 3)
    for j in X:
        u = g.random()
        if u < 0.7:
            v = round(g.randint(1, 20) / g.choice(dens), k)
        elif u < 0.85:
            v = float(g.randint(1, 5))
        elif u < 0.93:
            v = g.choice([0.25, 0.5, 0.125, 1.5])
        else:
            continue
        c[j] = v * g.choice([1, 1, -1])
    # 割り当て (等式)
    for _ in range(g.randint(0, 3)):
        S = g.sample(X, g.randint(2, min(6, n)))
        row([(j, 1.0) for j in S], 1.0, 1.0)
    # ナップサック・被覆 (広く重ね、右辺は係数の和の 3〜6 割にして前処理だけでは解けない形にする)
    for _ in range(g.randint(4, 10)):
        S = g.sample(X, g.randint(8, min(20, n)))
        a = [float(g.randint(1, 20)) for _ in S]
        if g.random() < 0.5:
            row(list(zip(S, a)), -inf, float(int(sum(a) * g.uniform(0.3, 0.6))))
        else:
            row(list(zip(S, a)), float(int(sum(a) * g.uniform(0.3, 0.6))), inf)
    # 費用のある連続列 (試作は使わない形: 今の刻みのまま)
    if g.random() < 0.15:
        w = var(0.0, float(g.randint(1, 4)), False); c[w] = round(1.0 / g.choice(dens), k)
        S = g.sample(X, min(n, 3))
        row([(w, 1.0)] + [(j, -1.0) for j in S], -inf, 0.0)
    # 費用のある固定の列 (端数の値もある)
    if g.random() < 0.2:
        v = g.choice([1.0, 2.0, 0.5, 1.37]); f = var(v, v, g.random() < 0.5 and v == round(v)); c[f] = round(g.randint(1, 9) / g.choice(dens), k)
    off = g.choice([0.0, 0.0, 0.3, -2.0, 5.5])
    sense = g.choice(["minimize", "minimize", "maximize"])
    return (lo, up, c, it, rows, rlo, rup, off, sense)


if __name__ == "__main__":
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0; t0 = time.time(); st = {}; rat = 0; rat_nodes = 0
    for seed in range(start, start + N):
        lp = gen(seed)
        hs, ho = fo.highs(lp); os_, oo, x = fo.ours(lp)
        hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded", "Primal infeasible or unbounded": "unbounded"}.get(hs, hs)
        ok = (hmap == os_ or {hmap, os_} <= {"unbounded", "infeasible_or_unbounded", "infeasible"}) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
        if ok and x is not None:
            ok = fo.feasible(lp, x) and abs(sum(cc * v for cc, v in zip(lp[2], x)) + lp[7] - oo) <= 1e-6 * (1 + abs(oo))
        st[os_] = st.get(os_, 0) + 1
        # 刻みが 10 進で書けない (丸めた有理数の形で付いた) か: s × 1e10 が整数でない
        ss = [float(v) for v in re.findall(r"OBJINT c: lattice Some\(ObjLat \{ s: ([-0-9.e]+),", fo.LASTLOG[0])]
        if any(abs(v * 1e10 - round(v * 1e10)) > 1e-3 for v in ss):
            rat += 1; rat_nodes += fo.NODES[-1] > 0
        if not ok:
            bad += 1
            if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
    print("bad", bad, "of", N, "status", st, "rational step", rat, "rational step and nodes>0", rat_nodes, "with nodes>0", sum(n > 0 for n in fo.NODES), "time %.1f" % (time.time() - t0))
