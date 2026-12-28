"""HiGHS の最後の根の LP のカットのうち、何本・どの種類で界の伸びが埋まるか: python3 greedy.py <…_last.mps> <…_last.src>
種類ごとに「だけ残す」「外す」、続けて、いちばん界を上げる 1 本を足していく (貪欲、上位 40 本の候補を LP で試す) を、伸びの半分・8 割まで。"""
import sys, highspy, numpy as np, scipy.sparse as sp
from collections import Counter
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(sys.argv[1]); src = open(sys.argv[2]).read(); lp = h.getLp(); m = lp.num_row_; inf = highspy.kHighsInf
lp.integrality_ = []; h.passModel(lp); lo = np.array(lp.row_lower_); up = np.array(lp.row_upper_); C = [i for i in range(m) if src[i] != "M"]
def setr(I, on):
    for i in I: h.changeRowBounds(i, lo[i], up[i]) if on else h.changeRowBounds(i, -inf, inf)
def val(): h.run(); return h.getObjectiveValue()
A = lp.a_matrix_; M = (sp.csc_matrix if "Col" in str(A.format_) else sp.csr_matrix)((A.value_, A.index_, A.start_), shape=(m, lp.num_col_)).tocsr()
full = val(); setr(C, False); base = val(); print(f"カットなし {base:.1f} 全部 {full:.1f} 本数 {dict(Counter(src[i] for i in C))}")
for t in sorted(set(src) - {"M"}):
    I = [i for i in C if src[i] == t]; J = [i for i in C if src[i] != t]
    setr(I, True); a = val(); setr(J, True); setr(I, False); b = val(); setr(C, False); print(f"  種類 {t} ({len(I)}): だけ {(a-base)/(full-base):.3f} 外すと {(b-base)/(full-base):.3f}")
cur = base; S = []; left = set(C)
while cur < base + 0.8 * (full - base) and len(S) < 60:
    x = np.array(h.getSolution().col_value) if S else (val(), np.array(h.getSolution().col_value))[1]
    act = M @ x; nr = np.sqrt(np.asarray(M.multiply(M).sum(1)).ravel()); v = np.maximum(act - up, lo - act) / np.maximum(nr, 1e-12)
    cand = sorted((i for i in left if v[i] > 1e-7), key=lambda i: -v[i])[:40]
    if not cand: break
    best = (-1e99, None)
    for i in cand:
        setr([i], True); z = val(); setr([i], False); best = max(best, (z, i))
    z, i = best; setr([i], True); cur = val(); S.append(i); left.discard(i); r = M[i]
    if len(S) <= 12 or cur >= base + 0.5 * (full - base) > prev: print(f"  {len(S)} 本目 {src[i]} -> {cur:.0f} ({(cur-base)/(full-base):.2f}) 長さ {r.nnz}", " ".join(f"{q:+.3g}*{lp.col_names_[j]}(c{lp.col_cost_[j]:g})" for j, q in list(zip(r.indices, r.data))[:7]), f"[{lo[i]:.3g},{up[i]:.3g}]")
    prev = cur
print(f"貪欲 {len(S)} 本で {(cur-base)/(full-base):.2f}、種類 {dict(Counter(src[i] for i in S))}")
