"""当方の前処理の後の LP に HiGHS の前処理をかけて消えた列を、postsolve で確かめて分ける: 固定か、0-1 列 1 本の 1 次式か、ほかの列と同じか。
消えた列の値を、縮んだ問題の無作為な点 (境界の中の値) から postsolve で戻し、当てはめる。python3 subst.py 問題"""
import collections, json, random, sys, highspy, numpy as np
T = "/tmp/claude-0/s/626640800549/scratchpad"; p = sys.argv[1]
import os
F = f"{T}/i3_{p}.mps" if os.path.exists(f"{T}/i3_{p}.mps") else f"{T}/i2_{p}.mps"
h = highspy.Highs(); h.setOptionValue("log_to_console", False); h.setOptionValue("threads", 1); h.readModel(F); l0 = h.getLp(); h.presolve(); l1 = h.getPresolvedLp()
N0, N1 = list(l0.col_names_), list(l1.col_names_); I = {c: x == highspy.HighsVarType.kInteger for c, x in zip(N0, l0.integrality_)}; b = {c: (a, u) for c, a, u in zip(N0, l0.col_lower_, l0.col_upper_)}
gone = [c for c in N0 if c not in set(N1) and b[c][0] != b[c][1]]
rng = random.Random(1); X = []
for _ in range(40):
    s = highspy.HighsSolution(); v = []
    for c, a, u in zip(N1, l1.col_lower_, l1.col_upper_):
        a, u = max(a, -100.0), min(u, 100.0); v.append(rng.choice((a, u)) if u - a <= 1 else rng.uniform(a, u))
    s.col_value = v; s.value_valid = True; h.postsolve(s); X.append(list(h.getSolution().col_value))
X = np.array(X); ix = {c: j for j, c in enumerate(N0)}; K = [ix[c] for c in N1 if I[c]]; B = X[:, K]; cnt = collections.Counter(); ex = {}; Z = B - B.mean(0); n = np.linalg.norm(Z, axis=0); Z = Z / np.where(n > 0, n, 1)
for c in gone:
    y = X[:, ix[c]]; k = "固定"
    if np.ptp(y) > 1e-7:
        k = "ほか"; yy = (y - y.mean()) / np.linalg.norm(y - y.mean()); r = np.abs(yy @ Z); j = int(r.argmax())
        if r[j] > 1 - 1e-9: k = "0-1/整数列の 1 次式"; ex.setdefault(k + str(I[c]), (c, b[c], N0[K[j]], b[N0[K[j]]]))
    cnt[k, "整数" if I[c] else "連続"] += 1
def lp(eqs):
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("time_limit", 200.0); g.readModel(F); n = g.getNumCol(); g.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    for j, k, c0, c1 in eqs: g.addRow(c0, c0, 2, [j, k], [1.0, -c1])
    g.run(); return round(g.getInfo().objective_function_value, 6) if g.getModelStatus() == highspy.HighsModelStatus.kOptimal else g.modelStatusToString(g.getModelStatus())
eq = {"整数": [], "連続": []}
for c in gone:
    y = X[:, ix[c]]
    if np.ptp(y) <= 1e-7: continue
    yy = (y - y.mean()) / np.linalg.norm(y - y.mean()); r = np.abs(yy @ Z); j = int(r.argmax())
    if r[j] > 1 - 1e-9:
        x = B[:, j]; c1 = float((y.max() - y.min()) / np.ptp(x)) * (1 if np.dot(y - y.mean(), x - x.mean()) > 0 else -1); eq["整数" if I[c] else "連続"].append((ix[c], K[j], float(y[0] - c1 * x[0]), c1))
V = {"base": lp([]), "連続の代入": lp(eq["連続"]), "整数の代入": lp(eq["整数"]), "両方": lp(eq["整数"] + eq["連続"])}
print(json.dumps({"problem": p, "lp": V, "gone": len(gone), "kinds": {"/".join(k): v for k, v in cnt.items()}, "ex": list(ex.values())}, ensure_ascii=False))
