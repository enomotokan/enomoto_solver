"""机上計算 (desk.py) の締めを、整数を外した元の LP に行として足して下界を確かめ、時刻ごとの物差しの表を出す (小さい LP、HiGHS): python3 desk_lp.py <mps>
行: 向き d ごとに d·x(t) ≥ s_t(d) と、写し d·v(t+1,k) ≥ s_t(d) z(t+1,k) (z=1 なら v = x(t)、z=0 なら v = 0 なので正しい)"""
import contextlib, io, math, sys, highspy
F = sys.argv[1]
with contextlib.redirect_stdout(io.StringIO()): sys.argv = ["desk.py", F]; exec(open("desk.py").read())
K = highspy.kHighsInf
def load():
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(F); lp = h.getLp()
    for j in range(lp.num_col_): h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
    return h, {n: j for j, n in enumerate(lp.col_names_)}
def add(h, C, t, d, s):
    r = [(C[f"x({t},{j + 1})"], d[j]) for j in (0, 1) if d[j]]; h.addRow(s, K, len(r), [a for a, _ in r], [b for _, b in r])
    if t < 30:
        for k in (1, 2, 3): q = [(C[f"v({t + 1},{k},{j + 1})"], d[j]) for j in (0, 1) if d[j]] + [(C[f"z({t + 1},{k})"], -s)]; h.addRow(0.0, K, len(q), [a for a, _ in q], [b for _, b in q])
def solve(h):
    h.run(); assert h.modelStatusToString(h.getModelStatus()) == "Optimal", h.modelStatusToString(h.getModelStatus()); i = h.getInfo(); return i.objective_function_value, h.getSolution().col_value, i.simplex_iteration_count
h, C = load(); print(f"元の LP: {solve(h)[0]:.6g}\n\n| 向き | 行を足した LP | 足した行 |\n|---|---|---|")
for nd in (2, 3, 5, 9, 17):
    D = [(math.cos(math.pi / 2 * i / (nd - 1)), math.sin(math.pi / 2 * i / (nd - 1))) for i in range(nd)]; D[0], D[-1] = (1.0, 0.0), (0.0, 1.0); s = [d[0] * x0[0] + d[1] * x0[1] for d in D]; h, C = load(); n0 = h.getNumRow()
    for t in range(1, 31):
        s = [min(smin(D, s, T(t, k, d)) for k in range(3)) for d in D]
        for d, v in zip(D, s): add(h, C, t, d, v)
    print(f"| {nd} 等分 | {solve(h)[0]:.6f} | {h.getNumRow() - n0} |")
h, C = load(); n0 = h.getNumRow()
for t in range(1, 31):
    V = H[t]; E = [((1.0, 0.0), min(p[0] for p in V)), ((0.0, 1.0), min(p[1] for p in V))]
    for a, b in zip(V, V[1:]): d = (a[1] - b[1], b[0] - a[0]); q = max(d); d = (d[0] / q, d[1] / q); E.append((d, min(d[0] * p[0] + d[1] * p[1] for p in V)))
    for d, v in E: add(h, C, t, d, v)
print(f"| 凸包の辺 | {solve(h)[0]:.6f} | {h.getNumRow() - n0} |")
M = {t: abs(col[f"z({t},1)"][f"VarBound1({t},1,1)"]) for t in range(1, 31)}
for nm, get in (("列ごとの下限 (m=1、`g` と同じ)", lambda t: [((1.0, 0.0), LB[1][t][0]), ((0.0, 1.0), LB[1][t][1])]), ("凸包の辺の向き", None)):
    print(f"\n### {nm}: 時刻の順に足す\n\n| t | (い) 次の時刻の M の下側の縮み (1 − 締めた下限の大きさ ÷ M) | (ろ) この締めがないと締まらない先の列 | (は) LP の下界 前 → 後 | (に) 今の LP の x(t) (足す前) | 切るか・深さ | 次の LP の反復 |\n|---|---|---|---|---|---|---|"); h, C = load(); v0, X, _ = solve(h)
    for t in range(1, 31):
        V = H[t]; E = get(t) if get else [((1.0, 0.0), min(p[0] for p in V)), ((0.0, 1.0), min(p[1] for p in V))] + [(d, min(d[0] * p[0] + d[1] * p[1] for p in V)) for a, b in zip(V, V[1:]) for d in [(a[1] - b[1], b[0] - a[0])]]
        x = [X[C[f"x({t},{j})"]] for j in (1, 2)]; dep = max((s - d[0] * x[0] - d[1] * x[1]) / math.hypot(*d) for d, s in E); vz = [(s * X[C[f"z({t + 1},{k})"]] - d[0] * X[C[f"v({t + 1},{k},1)"]] - d[1] * X[C[f"v({t + 1},{k},2)"]]) / math.hypot(*d, s) for d, s in E for k in (1, 2, 3)] if t < 30 else [0]
        for d, s in E: add(h, C, t, d, s)
        v1, X, it = solve(h); m = f"{1 - max(abs(s) for d, s in E[:2]) / M[t + 1]:.4f}" if t < 30 else "-"
        print(f"| {t} | {m} | {2 * (30 - t)} | {v0:.4g} → {v1:.6g} | {x[0]:.3g}, {x[1]:.3g} | {'切る' if max(dep, *vz) > 1e-9 else '切らない'} {dep:.3g} (写し {max(vz):.3g}) | {it} |"); v0 = v1
