"""目的の打ち切り値だけから列の上下限を締めた問題を書く: python3 bndprop.py <入.mps> <打ち切り値> <出.mps> [all=連続列も書く]。行の活動の伝播だけ (目的の行 <= 打ち切り値を足す)。変わらなくなるか 50 巡まで。"""
import sys, collections, numpy as np, highspy, scipy.sparse as sp
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); lp = h.getLp(); z = float(sys.argv[2]); n, m = lp.num_col_, lp.num_row_; A = lp.a_matrix_
M = (sp.csc_matrix((A.value_, A.index_, A.start_), shape=(m, n)).tocsr() if A.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix((A.value_, A.index_, A.start_), shape=(m, n)))
c = np.array(lp.col_cost_); M = sp.vstack([M, sp.csr_matrix(c)]).tocsr(); rl = np.append(np.array(lp.row_lower_), -np.inf); ru = np.append(np.array(lp.row_upper_), z - lp.offset_); l, u = np.array(lp.col_lower_), np.array(lp.col_upper_); I = np.array([int(t) for t in lp.integrality_]) == 1; R = np.repeat(np.arange(m + 1), np.diff(M.indptr)); J, V = M.indices, M.data
for it in range(50):
    lo = np.where(V > 0, V * l[J], V * u[J]); hi = np.where(V > 0, V * u[J], V * l[J]); il, ih = np.isinf(lo), np.isinf(hi); s = lambda w: np.bincount(R, w, m + 1); nl, nh, sl, sh = s(il), s(ih), s(np.where(il, 0, lo)), s(np.where(ih, 0, hi))
    rest = np.where(nl[R] - il == 0, sl[R] - np.where(il, 0, lo), -np.inf); resth = np.where(nh[R] - ih == 0, sh[R] - np.where(ih, 0, hi), np.inf); a = (ru[R] - rest) / V; b = (rl[R] - resth) / V; U, L = np.full(n, np.inf), np.full(n, -np.inf); np.minimum.at(U, J, np.where(V > 0, a, b)); np.maximum.at(L, J, np.where(V > 0, b, a))
    U = np.where(I, np.floor(U + 1e-6), U + 1e-6 * (1 + np.abs(U))); L = np.where(I, np.ceil(L - 1e-6), L - 1e-6 * (1 + np.abs(L))); u2, l2 = np.minimum(u, np.nan_to_num(U, nan=np.inf, posinf=np.inf, neginf=-np.inf)), np.maximum(l, np.nan_to_num(L, nan=-np.inf, posinf=np.inf, neginf=-np.inf)); ch = int((np.where(np.isinf(u) & np.isinf(u2), 0, u - u2) > 1e-3).sum() + (np.where(np.isinf(l) & np.isinf(l2), 0, l2 - l) > 1e-3).sum()); u, l = u2, l2
    print("巡", it, "動いた", ch, "無限の整数列", int((I & (np.isinf(l) | np.isinf(u))).sum()), flush=True)
    if not ch or it > 15: break
for j in (range(n) if len(sys.argv) > 4 and sys.argv[4] == "all" else np.where(I)[0]): h.changeColBounds(int(j), float(l[j]), float(u[j]))
print(collections.Counter(zip(l[I], u[I])).most_common(5)); h.writeModel(sys.argv[3])
