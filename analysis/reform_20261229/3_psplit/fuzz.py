"""拡張の LP とカットが 0-1 の解を切らないかを、小さい乱数の問題の総当たりで確かめる: python fuzz.py 件数 [開始の種]
0-1 列 (組 Σz = 1・≤ 1・単独の y) と整数の列 2〜3 本 (箱 0..U) の格子点を全部並べ、(1) 拡張の LP に点を固定して実行可能、(2) カットを満たす、(3) 拡張の LP ≤ 整数の最適値、
(4) カットを足した LP ≥ 拡張の LP (P < n では h_k を部分和の箱でなく列の箱で取るので、カットの方が強いことがある)、を見る"""
import itertools, random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from psplit import *; import cuts
def gen(s):
    g = random.Random(s); lb, ub, it, c, R = [], [], [], [], []
    def v(l, u, k): lb.append(l); ub.append(u); it.append(k); c.append(g.randint(-9, 9)); return len(lb) - 1
    nz = 0; G = []
    while nz < 4:
        k = g.choice([1, 2, 3]); G.append([v(0, 1, 1) for _ in range(k)]); nz += k
        if k > 1: R.append(([(j, 1.0) for j in G[-1]], 1.0 if g.random() < 0.6 else -INF, 1.0))
    X = [v(g.choice([0, -1]), g.randint(1, 4), 1 if g.random() < .5 else 0) for _ in range(g.randint(2, 3))]; Z = [j for q in G for j in q]
    for _ in range(g.randint(2, 6)):
        r = [(j, float(g.randint(-3, 3))) for j in g.sample(X, g.randint(1, len(X)))] + [(j, float(g.randint(-9, 9))) for j in g.sample(Z, g.randint(1, 2))]; r = [q for q in r if q[1]]
        if not r: continue
        b = float(g.randint(-2, 6)); R.append((r, -INF, b) if g.random() < .7 else (r, b - 4, b) if g.random() < .5 else (r, -b, INF))
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    for l, u, q in zip(lb, ub, c): h.addVar(float(l), float(u)); h.changeColCost(h.getNumCol() - 1, float(q))
    for j in range(len(lb)): h.changeColIntegrality(j, highspy.HighsVarType.kInteger if it[j] or j in Z else highspy.HighsVarType.kContinuous)
    for r, l, u in R: h.addRow(l, u, len(r), np.array([j for j, _ in r], np.int32), np.array([x for _, x in r]))
    return h, lb, ub, R, c
bad = used = pts = gain = cutn = 0; N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
for s in range(s0, s0 + N):
    h, lb, ub, R, c = gen(s); P = Prob(h); ds, _ = disjunctions(P)
    if not ds: continue
    F = [x for x in itertools.product(*[range(int(l), int(u) + 1) for l, u in zip(lb, ub)]) if all(l - 1e-9 <= sum(v * x[j] for j, v in r) <= u + 1e-9 for r, l, u in R)]
    if not F: continue
    used += 1; z0 = solve(Ext(P).model(), 10)[0]
    for p in (1, 2, 0):
        e = Ext(P)
        for d in ds: e.add(d, p)
        g = e.model(); z, st, _ = solve(g, 10); opt = min(sum(a * b for a, b in zip(c, x)) for x in F)
        if st != "Optimal": bad += 1; print("種", s, p, st); continue
        cs, nb = cuts.make(P, e, g); cutn += len(cs)
        for q, b in cs:
            w = max(sum(v * x[j] for j, v in q) for x in F) - b
            if w > 1e-6: bad += 1; print("種", s, "P", p, "カットが切る", w)
        if z > opt + 1e-6: bad += 1; print("種", s, "P", p, "LP", z, "> 最適", opt)
        H = highspy.Highs(); H.setOptionValue("output_flag", False); lp = P.lp; lp.integrality_ = []; H.passModel(lp)
        for q, b in cs: H.addRow(-INF, b, len(q), np.array([j for j, _ in q], np.int32), np.array([v for _, v in q]))
        zc = solve(H, 10)[0]
        if zc < z - 1e-5 * (1 + abs(z)): bad += 1; print("種", s, "P", p, "カットの LP", zc, "拡張", z)
        if p == 0:
            gain += z > z0 + 1e-6
            for x in random.Random(s).sample(F, min(5, len(F))):
                pts += 1
                for j, v in enumerate(x): g.changeColBounds(j, float(v), float(v))
                if solve(g, 10)[1] != "Optimal": bad += 1; print("種", s, "点を切る", x)
print("誤り", bad, "問", used, "点", pts, "カット", cutn, "LP が伸びた", gain)
