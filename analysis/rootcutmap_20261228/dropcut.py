"""HiGHS の 1 周目の LP から、カットを 1 本ずつ外す・1 本だけ残す、で効きを見る: python3 dropcut.py <LP.mps> <カットの本数>"""
import sys, highspy, numpy as np
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); nc = int(sys.argv[2]); lp = h.getLp(); m = lp.num_row_
h.setOptionValue("threads", 1)
inf = highspy.kHighsInf; lp.integrality_ = []; h.passModel(lp); h.run(); full = h.getObjectiveValue(); print("全部", full, "行", m)
lo = list(lp.row_lower_); up = list(lp.row_upper_); C = range(m - nc, m)
for i in C: h.changeRowBounds(i, -inf, inf)
h.run(); base = h.getObjectiveValue(); print("カットなし", base)
one = {}
for i in C:
    h.changeRowBounds(i, lo[i], up[i]); h.run(); one[i] = h.getObjectiveValue(); h.changeRowBounds(i, -inf, inf)
for i in C: h.changeRowBounds(i, lo[i], up[i])
h.run(); x = np.array(h.getSolution().col_value)
A = lp.a_matrix_; import scipy.sparse as sp
M = (sp.csc_matrix if "Col" in str(A.format_) else sp.csr_matrix)((A.value_, A.index_, A.start_), shape=(m, lp.num_col_)).tocsr()
for i in sorted(C, key=lambda i: -one[i]):
    h.changeRowBounds(i, -inf, inf); h.run(); d = h.getObjectiveValue(); h.changeRowBounds(i, lo[i], up[i])
    r = M[i]; print(f"行 {i} だけ {one[i]-base:+.1f} 外すと {d-full:+.1f} 長さ {r.nnz} [{lo[i]:.4g}, {up[i]:.4g}]", " ".join(f"{v:+.4g}*{lp.col_names_[j]}(c{lp.col_cost_[j]:g},u{lp.col_upper_[j]:g})" for j, v in list(zip(r.indices, r.data))[:10]))
