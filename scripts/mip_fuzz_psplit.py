"""大 M の離接を必ず含む小さい問題で、MIP の結果を総当たりと比べる (analysis/reform_20261229/3_psplit、試作 PSPLIT の検査用)。

使い方: python3 scripts/mip_fuzz_psplit.py 件数 [開始シード]   (札は環境変数でそのまま渡す。例 ENOMOTO_MIP_PSPLIT=1bt)
- 0-1 列の組 (Σ = 1・≤ 1・単独の y) を 4〜8 本分と、整数か連続の列 2〜4 本 (箱は有限か片側無限)。場合ごとの条件 a x ≤ b + M(1 − z) を、締めた M・緩い M・大きい M で入れる。
- 0-1 列の全部の組み合わせを並べ、残りは HiGHS (整数列があれば MIP、許容 1e-9) で解いて最も良い値と比べる。値が違うか、返した解が破れていれば bad。
- FUZZ_NEG=1: 0-1 列の半分ほどを 1 − y に置き換える (組の行 Σ z = 1 に負の係数が混じる形)。
- FUZZ_BIG=1: 組と列を増やす (小さいままだと根のカットの前に解けて、試作のカットがほとんど出ない)。カットの出た数は ENOMOTO_MIP_LOG=1 の stderr の「PSPLIT: whole」で数える。"""
import itertools, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import highspy, numpy as np
from mip_fuzz_bigm import ours, viol
inf = float("inf"); BIG = os.environ.get("FUZZ_BIG") == "1"
def gen(seed):
    g = random.Random(seed); lo, up, c, it, rows, rlo, rup, G = [], [], [], [], [], [], [], []
    def var(l, u, i, co): lo.append(float(l)); up.append(float(u)); it.append(i); c.append(float(co)); return len(lo) - 1
    def add(r, l, u): rows.append(r); rlo.append(float(l)); rup.append(float(u))
    nb = 0; want = g.randint(7, 10) if BIG else g.randint(4, 8)
    while nb < want:
        k = g.choice([1, 1, 2, 3, 4]); J = [var(0, 1, True, g.randint(-6, 9)) for _ in range(k)]; nb += k; eq = k > 1 and g.random() < 0.6
        if k > 1: add([(j, 1.0) for j in J], 1 if eq else -inf, 1)
        G.append((J, eq))
    frac = g.random() < 0.3; X = [var(g.choice([0, 0, -3]), g.choice([5, 10, 10, inf]), g.random() < 0.4, g.randint(-3, 6)) for _ in range(g.randint(4, 7) if BIG else g.randint(2, 4))]
    for J, eq in G:
        S = g.sample(X, g.randint(2, len(X)))
        for k in range(len(J) + (0 if eq else 1)):
            for _ in range(g.choice([0, 1, 1, 1, 2])):
                T = g.sample(S, g.randint(1, len(S))); a = [round(g.uniform(-3, 3), 1) if frac else float(g.choice([-2, -1, -1, 1, 1, 2, 3])) for _ in T]; b = float(g.randint(-4, 8))
                hi = sum(v * (up[j] if v > 0 else lo[j]) for j, v in zip(T, a) if v); M = max(hi - b, 1.0) if hi < inf else 100.0; M *= g.choice([1, 1, 1.5, 10]); M = 1e4 if g.random() < 0.05 else M
                r = [(j, v) for j, v in zip(T, a) if v]
                if not r: continue
                r, u = (r + [(J[k], M)], b + M) if k < len(J) else (r + [(j, -M) for j in J], b)
                if g.random() < 0.2: add([(j, -v) for j, v in r], -u, inf)
                else: add(r, -inf, u)
    for _ in range(g.randint(0, 3)):
        r = [(j, float(g.randint(-3, 3))) for j in g.sample(range(len(lo)), g.randint(2, 4))]; r = [e for e in r if e[1]]
        if r: add(r, -inf, g.randint(0, 9))
    if any(up[j] == inf for j in X): add([(j, 1.0) for j in X], -inf, 40)
    if os.environ.get("FUZZ_NEG") == "1":
        F = {j for j in range(nb) if g.random() < 0.5}
        for i, r in enumerate(rows):
            d = sum(v for j, v in r if j in F); rows[i] = [(j, -v if j in F else v) for j, v in r]; rlo[i] -= d; rup[i] -= d
        for j in F: c[j] = -c[j]
    return (lo, up, c, it, rows, rlo, rup), nb
def brute(lp, nb):
    lo, up, c, it, rows, rlo, rup = lp; n = len(lo); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("primal_feasibility_tolerance", 1e-9); h.setOptionValue("mip_feasibility_tolerance", 1e-9); h.setOptionValue("threads", 1)
    for j in range(nb, n):
        h.addVar(lo[j], up[j]); h.changeColCost(j - nb, c[j])
        if it[j]: h.changeColIntegrality(j - nb, highspy.HighsVarType.kInteger)
    A = np.zeros((len(rows), nb)); keep = []
    for i, r in enumerate(rows):
        s = [(j - nb, v) for j, v in r if j >= nb]
        for j, v in r:
            if j < nb: A[i, j] += v
        if s: keep.append(i); h.addRow(-inf, inf, len(s), np.array([j for j, _ in s], np.int32), np.array([v for _, v in s]))
    best = None; pure = [i for i in range(len(rows)) if i not in set(keep)]; rl, ru = np.array(rlo), np.array(rup)
    for z in itertools.product((0, 1), repeat=nb):
        a = A @ np.array(z, float)
        if any(a[i] < rl[i] - 1e-9 or a[i] > ru[i] + 1e-9 for i in pure): continue
        for q, i in enumerate(keep): h.changeRowBounds(q, rl[i] - a[i], ru[i] - a[i])
        h.run(); s = h.getModelStatus()
        if s == highspy.HighsModelStatus.kOptimal:
            v = h.getInfo().objective_function_value + sum(c[j] for j in range(nb) if z[j]); best = v if best is None else min(best, v)
        elif s not in (highspy.HighsModelStatus.kInfeasible, highspy.HighsModelStatus.kUnboundedOrInfeasible): raise RuntimeError(h.modelStatusToString(s))
    return best
if __name__ == "__main__":
    N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0; bad = none = 0; t0 = time.time()
    for seed in range(st, st + N):
        lp, nb = gen(seed); s, z, x = ours(lp); b = brute(lp, nb); none += b is None
        ok = s == "infeasible" if b is None else s == "optimal" and abs(z - b) <= 2e-6 * (1 + abs(b)); w = viol(lp, x) if x else None
        if not ok or (w and w[0] > 2e-6):
            bad += 1
            if bad <= 8: print("seed", seed, "ours", s, z, "総当たり", b, "破れ", w, flush=True)
    print("bad", bad, "of", N, "解なし", none, "time %.1f" % (time.time() - t0))
