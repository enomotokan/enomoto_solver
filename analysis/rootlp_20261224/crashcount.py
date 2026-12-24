"""書き出した根の LP で、`ENOMOTO_MIP_ROOTLP_CRASH=1` が始めの基底に入れる列の数を数える (crash_singletons と同じ決まり)。
使い方: python crashcount.py MPS ..."""
import sys, highspy, numpy as np
for f in sys.argv[1:]:
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.readModel(f); lp = h.getLp()
    A = lp.a_matrix_; st, ix, v = np.array(A.start_), np.array(A.index_), np.array(A.value_)
    c, l, u, rl, ru = (np.array(x) for x in (lp.col_cost_, lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_))
    if A.format_ != highspy.MatrixFormat.kColwise: print(f, '行の形'); continue
    j = np.where((np.diff(st) == 1) & (c != 0) & (l < u))[0]; i = ix[st[j]]; a = v[st[j]]
    sg = np.where(ru[i] < 1e29, 1.0, -1.0); eq = rl[i] == ru[i]
    ok = eq | (c[j] / (sg * a) < 0)
    m = lp.num_row_; k = len(set(i[ok]))
    print(f"{f.split('/')[-1][:-4]:26} 行 {m:7} 入れる列 {k:6} ({100*k/m:.1f}%) うち等式 {len(set(i[ok & eq]))}", flush=True)
