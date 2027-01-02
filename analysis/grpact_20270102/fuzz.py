"""突き合わせ: 「ちょうど 1 つ」「高々 1 つ」(補の文字・倍率つきも) の組と、選びの上下限・ナップサック・大 M・余分な行・連続列を混ぜた小さい乱数の MIP を、当方と HiGHS で解いて比べる。
ENOMOTO_MIP_GRPACT=.. PYTHONPATH=<当方の python> python3 fuzz.py <種の始め> <数> <スレッド> → 食い違いと、HiGHS で解あり・解なしの数 (../preswap_20270102/fuzz_eqact.py を広げたもの)"""
import os, sys, tempfile; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "presgap_20270102/tools")); import lib, highspy, numpy as np, scipy.sparse as sp
from enomoto_solver import benchmark_highs as bh
s0, N, T = map(int, sys.argv[1:4]); INF = float("inf"); bad = opt = infs = 0; f = tempfile.mktemp(suffix=".mps")
for sd in range(s0, s0 + N):
    g = np.random.default_rng([77, sd]); ng = int(g.integers(2, 6)); sz = g.integers(2, 6, ng); nb = int(sz.sum()); ex = int(g.integers(0, 4)); nc = int(g.integers(1, 4)); ni = int(g.integers(0, 3)); n = nb + ex + nc + ni; R = []; st = np.cumsum([0, *sz])
    for k in range(ng + int(g.integers(0, 3))):  # 組: 自分の範囲か、重なる選び
        I0 = np.arange(st[k], st[k + 1]) if k < ng else g.choice(nb, min(nb, int(g.integers(2, 5))), False); r = np.zeros(n); q = float(g.choice([1, 1, 1, 3, .7])); neg = g.random(len(I0)) < (.3 if g.random() < .25 else 0); r[I0] = np.where(neg, -q, q); b = q * (1 - neg.sum())
        if g.random() < .2: r[I0] *= g.integers(3, 6, len(I0)) / 3; b = q * 5 / 3 - q * neg.sum() if not neg.any() else float(r[r < 0].sum() + q * 5 / 3); R.append((r, -INF, b))  # 重みの違う組
        else: R.append((r, b if g.random() < .5 else -INF, b))
    den = g.choice([1, 1, 3, 7])
    for _ in range(int(g.integers(2, 8))):
        r = np.zeros(n); kind = g.integers(5)
        if kind == 0: k = g.integers(ng); r[nb + ex + g.integers(nc)] = 1; r[st[k]:st[k + 1]] = -g.integers(-3, 20, sz[k]) / den; R.append((r, 0 if g.random() < .7 else float(g.integers(-5, 6)), INF))  # z >= Σ a x
        elif kind == 1: r[:nb] = g.integers(0, 12, nb) * (g.random(nb) < .7); r[nb:] = g.integers(-4, 5, n - nb) * (g.random(n - nb) < .5); R.append((r / den, -INF, float(r[:nb].sum()) / max(1, sz.mean()) * g.uniform(.6, 1.6) / den))
        elif kind == 2: k = g.integers(ng, size=2); r[st[k[0]]:st[k[0] + 1]] = 1; r[st[k[1]]:st[k[1] + 1]] = 1; r *= g.random(n) < .8; R.append((r, -INF, float(g.integers(1, 3))))  # 組 2 つの和 <= 1, 2
        elif kind == 3: k = g.integers(ng); r[nb + ex + g.integers(nc)] = 1; r[st[k]:st[k + 1]] = -g.integers(1, 20, sz[k]) / den; R.append((r, -INF, float(g.integers(0, 4))))  # z <= b + Σ a x
        else: r = g.integers(-6, 7, n) * (g.random(n) < .5); a = float(g.integers(-8, 9)); R.append((r.astype(float), a - float(g.integers(0, 6)), a) if g.random() < .5 else (r.astype(float), a - 6, INF))
    c = g.integers(-9, 9, n).astype(float); cont = slice(nb + ex, nb + ex + nc); ub = np.ones(n); lb = np.zeros(n); ub[cont] = g.integers(1, 30, nc); ub[cont] = np.where(g.random(nc) < .4, INF, ub[cont]); lb[cont] = np.where(g.random(nc) < .5, 0, -20); c[cont] = np.where(ub[cont] == INF, np.abs(c[cont]) + 1, c[cont]); ub[nb + ex + nc:] = g.integers(1, 8, ni)
    I = np.ones(n, bool); I[cont] = False; A = sp.csc_matrix(np.array([r for r, _, _ in R])); m = dict(A=A, c=c, lb=lb, ub=ub, rl=np.array([float(a) for _, a, _ in R]), ru=np.array([float(b) for _, _, b in R]), I=I, cn=[f"c{j}" for j in range(n)], rn=[f"r{i}" for i in range(len(R))])
    lib.write(m, f); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 1e-9); h.readModel(f); h.run(); hs = h.modelStatusToString(h.getModelStatus()); v = h.getInfo().objective_function_value
    q = bh._read_our_model(Path(f))[0].solve(None, False, 20.0, 1e-9, None, T); o = q["objective"]
    if hs == "Optimal": opt += 1; ok = q["status"] == "optimal" and abs(o - v) <= 1e-5 * max(1, abs(v))
    elif "nfeasible" in hs and "nbounded" not in hs: infs += 1; ok = q["status"] == "infeasible"
    else: ok = True
    if not ok: bad += 1; print("食い違い", sd, hs, v, q["status"], o, flush=True)
print(f"種 {s0}〜 {N} 本 {T}T: 食い違い {bad} (最適 {opt}、解なし {infs})")
