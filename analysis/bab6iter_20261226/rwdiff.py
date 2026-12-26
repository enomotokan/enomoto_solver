"""PROPROW で変わった行の中身を比べる: python3 -I rwdiff.py <PROPROW ありの LP> <なしの LP> [見せる本数]。行番号がそろう (行数が同じ) 問題だけ。"""
import collections, sys, numpy as np, highspy
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); lp = h.getLp(); st, ix, v = (np.array(x) for x in (lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_)); c = np.repeat(np.arange(lp.num_col_), np.diff(st)); o = np.lexsort((c, ix)); p = np.concatenate([[0], np.cumsum(np.bincount(ix, minlength=lp.num_row_))]); return lp, c[o], v[o], p, np.array(lp.row_lower_), np.array(lp.row_upper_)
A, B = load(sys.argv[1]), load(sys.argv[2]); m = A[0].num_row_; assert m == B[0].num_row_; K = int(sys.argv[3]) if len(sys.argv) > 3 else 3
row = lambda X, i: (X[1][X[3][i]:X[3][i+1]], X[2][X[3][i]:X[3][i+1]], X[4][i], X[5][i])
la, ua, lb, ub = A[4], A[5], B[4], B[5]
d = [i for i in range(m) if A[3][i+1]-A[3][i] != B[3][i+1]-B[3][i] or not (np.array_equal(row(A, i)[0], row(B, i)[0]) and np.allclose(row(A, i)[1], row(B, i)[1]))]
print("変わった行", len(d), "等式", sum(lb[i] == ub[i] for i in d))
ln = lambda X: [X[3][i+1]-X[3][i] for i in d]; print("長さ なし", collections.Counter(ln(B)).most_common(6), "\n長さ あり", collections.Counter(ln(A)).most_common(6))
mg = lambda X: np.concatenate([np.abs(row(X, i)[1]) for i in d]); print("|係数| なし", mg(B).min(), mg(B).max(), "あり", mg(A).min(), mg(A).max())
cost = np.array(A[0].col_cost_)
s = lambda r: f"[{r[2]:.6g},{r[3]:.6g}] " + " ".join(f"{v:+g}*x{c}" + ("$" if cost[c] else "") for c, v in list(zip(*r[:2]))[:14]) + (f" …({len(r[0])})" if len(r[0]) > 14 else "")
for i in d[:: max(1, len(d) // K)][:K]: print(f"行 {i}\n  なし {s(row(B, i))}\n  あり {s(row(A, i))}")
new = collections.Counter(); 
for i in d: new.update(set(row(A, i)[0]) - set(row(B, i)[0]))
ca = np.bincount(A[1], minlength=A[0].num_col_); print("新しく入った列", len(new), [(int(c), k, "列の長さ", int(ca[c])) for c, k in new.most_common(5)])
