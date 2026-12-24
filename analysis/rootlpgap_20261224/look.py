"""当方の LP の最適解で破れる、HiGHS の前処理の後の行 (同じ名前の行の前後) を違反の大きい順に見せる。python3 look.py 問題 本数"""
import os, sys, highspy
T = "/tmp/claude-0/s/626640800549/scratchpad"; p = sys.argv[1]; F = f"{T}/i3_{p}.mps" if os.path.exists(f"{T}/i3_{p}.mps") else f"{T}/i2_{p}.mps"
def new(): h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(F); return h
def rows(lp):
    A = lp.a_matrix_; cw = A.format_ == highspy.MatrixFormat.kColwise; R = [{} for _ in range(lp.num_row_)]; s, ix, v = list(A.start_), list(A.index_), list(A.value_); N = list(lp.col_names_)
    for a in range(len(s) - 1):
        for k in range(s[a], s[a + 1]): R[ix[k] if cw else a][N[a if cw else ix[k]]] = v[k]
    return {n: (r, a, b) for n, r, a, b in zip(lp.row_names_, R, lp.row_lower_, lp.row_upper_)}
h = new(); l = h.getLp(); n = l.num_col_; R0 = rows(l); I = {c: ("B" if x == highspy.HighsVarType.kInteger and u - a <= 1 else "I" if x == highspy.HighsVarType.kInteger else "C", a, u) for c, x, a, u in zip(l.col_names_, l.integrality_, l.col_lower_, l.col_upper_)}
h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n); h.run(); x = dict(zip(l.col_names_, h.getSolution().col_value))
g = new(); g.presolve(); l1 = g.getPresolvedLp(); R1 = rows(l1); V = []
sc = 0
for k, (r, a, b) in R1.items():
    t = sum(v * x[c] for c, v in r.items()); d = max(a - t, t - b); m = max(abs(v) for v in r.values())
    if d > 1e-6 * m: V.append((d / m, k))
print(p, "破れた行", len(V), "/", len(R1))
f = lambda r: " ".join(f"{v:+.6g}*{c}[{I[c][0]} x={x[c]:.3g} {I[c][1]:g}..{I[c][2]:g}]" for c, v in list(r.items())[:7]) + (f" …{len(r)}項" if len(r) > 7 else "")
for d, k in sorted(V)[::-1][:int(sys.argv[2])]:
    print(f"- {k} 違反 {d:.3g}"); print("   前", (f(R0[k][0]), R0[k][1:]) if k in R0 else None); print("   後", f(R1[k][0]), R1[k][1:])
