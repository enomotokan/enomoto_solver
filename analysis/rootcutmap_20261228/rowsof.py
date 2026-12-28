"""列の入る行を並べる: python3 rowsof.py <LP.mps> <カットの本数> 列名…"""
import sys, highspy, scipy.sparse as sp
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); nc = int(sys.argv[2]); lp = h.getLp(); m = lp.num_row_; A = lp.a_matrix_
M = (sp.csc_matrix if "Col" in str(A.format_) else sp.csr_matrix)((A.value_, A.index_, A.start_), shape=(m, lp.num_col_)).tocsr()
I = lp.integrality_; ix = {n: i for i, n in enumerate(lp.col_names_)}; C = M.tocsc(); lp.integrality_ = []; h.passModel(lp)
for i in range(m - nc, m): h.changeRowBounds(i, -highspy.kHighsInf, highspy.kHighsInf)
h.run(); s = h.getSolution(); x = s.col_value; seen = set()
for n in sys.argv[3:]:
    j = ix[n]; print("==", n, "x", round(x[j], 5), "[", lp.col_lower_[j], lp.col_upper_[j], "] cost", lp.col_cost_[j], "整数" if len(I) and "nteger" in str(I[j]) else "連続")
    for i in C[:, j].indices:
        if i in seen or i >= m - nc: continue
        seen.add(i); r = M[i]; print(f"  行 {i} [{lp.row_lower_[i]:.5g}, {lp.row_upper_[i]:.5g}] 活動 {s.row_value[i]:.5g} 双対 {s.row_dual[i]:.3g}:", " ".join(f"{v:+.5g}*{lp.col_names_[k]}({x[k]:.3g},u{lp.col_upper_[k]:g}{'i' if len(I) and 'nteger' in str(I[k]) else ''})" for k, v in zip(r.indices[:16], r.data[:16])), f"… 長さ {r.nnz}" if r.nnz > 16 else "")
