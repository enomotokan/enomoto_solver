"""EQACT の突き合わせ: 「ちょうど 1 つ」の組・最小最大の列・大 M・連続列を混ぜた小さい乱数の MIP を当方と HiGHS で解いて比べる。
ENOMOTO_MIP_EQACT=.. PYTHONPATH=<当方の python> python3 fuzz_eqact.py <種の始め> <数> <スレッド> → 食い違いと、HiGHS で解あり・解なしの数"""
import os, sys, tempfile; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "presgap_20270102/tools")); import lib, highspy, numpy as np, scipy.sparse as sp
from enomoto_solver import benchmark_highs as bh
s0, N, T = map(int, sys.argv[1:4]); INF = float("inf"); bad = opt = infs = 0; f = tempfile.mktemp(suffix=".mps")
for sd in range(s0, s0 + N):
    g = np.random.default_rng(sd); ng = int(g.integers(1, 5)); sz = g.integers(2, 6, ng); nb = int(sz.sum()); ex = int(g.integers(0, 4)); nc = int(g.integers(1, 4)); ni = int(g.integers(0, 3)); n = nb + ex + nc + ni; R = []; st = np.cumsum([0, *sz])
    for k in range(ng): r = np.zeros(n); r[st[k]:st[k + 1]] = 1; R.append((r, 1, 1))
    if g.random() < .4: r = np.zeros(n); r[g.choice(nb, min(nb, 3), False)] = 1; R.append((r, 1, 1))  # 重なる組
    den = g.choice([1, 1, 3, 7])
    for _ in range(int(g.integers(2, 7))):
        r = np.zeros(n); kind = g.integers(3)
        if kind == 0: k = g.integers(ng); r[nb + ex + g.integers(nc)] = 1; r[st[k]:st[k + 1]] = -g.integers(-3, 20, sz[k]) / den; R.append((r, 0 if g.random() < .7 else float(g.integers(-5, 6)), INF))  # z >= Σ a x
        elif kind == 1: r[:nb] = g.integers(0, 12, nb) * (g.random(nb) < .7); r[nb:] = g.integers(-4, 5, n - nb) * (g.random(n - nb) < .5); R.append((r / den, -INF, float(r[:nb].sum()) / max(1, sz.mean()) * g.uniform(.6, 1.6) / den))
        else: r = g.integers(-6, 7, n) * (g.random(n) < .5); a = float(g.integers(-8, 9)); R.append((r.astype(float), a - float(g.integers(0, 6)), a) if g.random() < .5 else (r.astype(float), a - 6, INF))
    c = g.integers(-5, 9, n).astype(float); cont = slice(nb + ex, nb + ex + nc); ub = np.ones(n); lb = np.zeros(n); ub[cont] = np.where(g.random(nc) < .5, INF, g.integers(1, 30, nc)); lb[cont] = np.where(g.random(nc) < .3, -INF, 0); c[cont] = np.abs(c[cont]) + 1; lb[cont] = np.where(g.random(nc) < .5, lb[cont], -20); ub[nb + ex + nc:] = g.integers(1, 8, ni)
    I = np.ones(n, bool); I[cont] = False; A = sp.csc_matrix(np.array([r for r, _, _ in R])); m = dict(A=A, c=c, lb=lb, ub=ub, rl=np.array([float(a) for _, a, _ in R]), ru=np.array([float(b) for _, _, b in R]), I=I, cn=[f"c{j}" for j in range(n)], rn=[f"r{i}" for i in range(len(R))])
    lib.write(m, f); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 1e-9); h.readModel(f); h.run(); hs = h.modelStatusToString(h.getModelStatus()); v = h.getInfo().objective_function_value
    q = bh._read_our_model(Path(f))[0].solve(None, False, 20.0, 1e-9, None, T); o = q["objective"]
    if hs == "Optimal": opt += 1; ok = q["status"] == "optimal" and abs(o - v) <= 1e-5 * max(1, abs(v))
    elif "nfeasible" in hs and "nbounded" not in hs: infs += 1; ok = q["status"] == "infeasible"
    else: ok = True
    if not ok: bad += 1; print("食い違い", sd, hs, v, q["status"], o, flush=True)
print(f"種 {s0}〜 {N} 本 {T}T: 食い違い {bad} (最適 {opt}、解なし {infs})")
