"""codeeq.py の式の確かめ: 小さい乱数の問題を総当たりし、(1) 足した行が 0-1 の解を 1 つも切らない、(2) 組が 2 つなら足した後の LP の値が整数の最適値と同じ (凸包)"""
import itertools, sys
from codeeq import *
rng = np.random.default_rng(int(sys.argv[1])); cnt = collections.Counter(); INF = highspy.kHighsInf
def build(rows, n, ni, c):
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    for j in range(n): h.addVar(0.0, 1.0); h.changeColIntegrality(j, highspy.HighsVarType.kInteger); h.changeColCost(j, float(c[j]))
    for j in range(ni): h.addVar(-50.0, 50.0); h.changeColIntegrality(n + j, highspy.HighsVarType.kInteger)
    for lo, up, ix, v in rows: h.addRow(lo, up, len(ix), np.array(ix, dtype=np.int32), np.array(v, dtype=float))
    f = f"/tmp/claude-0/s/353909970205/scratchpad/cf{sys.argv[1]}.mps"; h.writeModel(f); return load(f)  # 列の並びにするため書いて読む
for it in range(int(sys.argv[2])):
    ng = int(rng.integers(2, 5)); mode = int(rng.integers(0, 3)); mode = 1 if ng > 2 else mode; sz = [int(rng.integers(1, 6 if ng == 2 else 4)) for _ in range(ng)]; n = sum(sz); off = np.cumsum([0] + sz); sc = rng.choice([1.0, 1.0, 0.5, 0.3])
    G = []; rows = []
    for g in range(ng):
        J = list(range(off[g], off[g + 1])); G.append(J)
        if len(J) > 1: rows.append((1.0 if rng.random() < .5 else -INF, 1.0, J, [1.0] * len(J)))
    a = rng.integers(-4, 5, n) * sc; J = [j for j in range(n) if a[j]]; ni = 0
    if len(J) < 2: continue
    pick = lambda: sum((a[g[k]] if (k := int(rng.integers(0, len(g) + (len(g) == 1 or 0)))) < len(g) else 0.0) for g in G); b = pick()
    if mode == 2:  # 整数の中間列 I (sc=1 のときだけ整数)
        if sc != 1.0: continue
        ni = 1; A = [j for j in G[0] if a[j]]; C = [j for j in G[1] if a[j]]
        if len(A) < 2 or len(C) < 2: continue
        rows += [(0.0, 0.0, A + [n], [a[j] for j in A] + [-1.0]), (b, b, C + [n], [a[j] for j in C] + [1.0])]
    elif mode == 1: rows.append((b, b, J, [a[j] for j in J]))
    else: rows.append((-INF, b, J, [a[j] for j in J]))
    c = rng.integers(-9, 10, n); h = build(rows, n, ni, c); _, R, k, _ = scan(h); cnt["問題"] += 1
    for q in k: cnt[q] += k[q] > 0
    best = np.inf
    for x in itertools.product((0, 1), repeat=n):
        x = np.array(x, float); I = float(sum(a[j] * x[j] for j in G[0])) if ni else 0.0; X = np.append(x, I)
        if all(lo - 1e-7 <= sum(X[i] * y for i, y in zip(ix, v)) <= up + 1e-7 for lo, up, ix, v in rows):
            best = min(best, float(c @ x))
            for q in R:
                s = sum(X[i] * y for i, y in q[1].items()); assert q[2] - 1e-6 <= s <= q[3] + 1e-6, ("解を切った", rows, x, q)
    if R and ng == 2 and all(len(g) == 1 or 1 for g in G) and (k["eq2"] or k["le2"]):
        h = build(rows, n, ni, c); add(h, R); z, st, _ = lpval(h)
        if st == "Optimal" and abs(z - best) < 1e-6: cnt["凸包 OK"] += 1
        elif best == np.inf and st == "Infeasible": cnt["凸包 OK (解なし)"] += 1
        else: cnt["凸包でない"] += 1; cnt["凸包でない_%s" % ("eq2" if k["eq2"] else "le2")] += 1; print(rows, c, z, st, best) if cnt["凸包でない"] < 3 else 0
print(dict(cnt))
