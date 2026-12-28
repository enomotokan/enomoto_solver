"""手元の問題を型で数える: (P) 区分線形化 = 0-1 列 (か連続列) の Σ λ = z / Σ λ = 1 の行 (長さ 8 以上) が 5 本以上あり、連続列と大 M の行がある
(T) 大 M の時間枠 = 連続 − 連続 + M·(0-1) の形の行 (3 列、0-1 の係数が最大) が 20 本以上。python3 family.py 問題 …"""
import sys, os, numpy as np, scipy.sparse as sp, highspy
for f in sys.argv[1:]:
    b = os.path.basename(f)[:-4]
    if "_q" in b or "_p" in b: continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); lp = h.getLp(); m, n = lp.num_row_, lp.num_col_; A = lp.a_matrix_
    R = sp.csc_matrix((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(m, n)).tocsr(); l, u = np.array(lp.col_lower_), np.array(lp.col_upper_)
    I = np.array([v != highspy.HighsVarType.kContinuous for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool); B = I & (l == 0) & (u == 1); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    pw = tm = bm = 0
    for i in range(m):
        s, e = R.indptr[i], R.indptr[i + 1]; J = R.indices[s:e]; a = np.abs(R.data[s:e]); k = e - s
        if k >= 8 and rl[i] == ru[i] and np.allclose(a, 1) and (~I[J]).sum() >= k - 1 and rl[i] in (0., 1., -1.) and (min((R.data[s:e] > 0).sum(), (R.data[s:e] < 0).sum()) <= 1): pw += 1
        if 2 <= k <= 4 and B[J].sum() == 1 and (~I[J]).sum() == k - 1 and rl[i] != ru[i]:
            bm += 1
            if k == 3 and np.allclose(a[~B[J]], 1) and a[B[J]][0] > 1: tm += 1
    if (pw >= 5 and bm) or tm >= 20: print(b, m, n, "λの行", pw, "大Mの行", bm, "時間枠の行", tm, flush=True)
