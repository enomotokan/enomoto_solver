"""「1 の数が 0 か 2」の組 (Σ_S x <= 2 と、全部の i の x_i <= Σ_{S∖i} x) を持つ問題を数える: PYTHONPATH=<highspy> python3 deg2.py <問題>。3 本以上の組だけ。"""
import collections, sys, highspy, numpy as np
from pathlib import Path
W = Path(__file__).resolve().parents[3]; p = sys.argv[1]; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(W / ".miplib_cache" / f"{p}.mps")); h.ensureRowwise(); lp = h.getLp(); A = lp.a_matrix_
st, ix, va = np.array(A.start_), np.array(A.index_), np.array(A.value_); m = lp.num_row_; D = collections.Counter(); T = set(); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
if len(st) == m + 1:
    for i in range(m):
        L = st[i + 1] - st[i]
        if not 3 <= L <= 60: continue
        v = va[st[i]:st[i + 1]]
        if not (np.abs(v) == abs(v[0])).all(): continue
        v = v / abs(v[0]); s = v.sum(); k = tuple(sorted(ix[st[i]:st[i + 1]].tolist())); lo, up = rl[i], ru[i]
        if s < 0: s, lo, up = -s, -up, -lo
        if s == L and up == 2 * abs(va[st[i]]): T.add(k)
        elif s == L - 2 and lo == 0 or (s == L - 2 == 1 and up == 0 and 0): D[k] += 1
n = sum(1 for k in T if D[k] == len(k)); print(p, "組", n, "/ Σ<=2 の行", len(T), flush=True)
