"""HiGHS 風の尺度付け (幾何平均の均し + 2 の冪に丸め + 列の最大で正規化) をかけた LP を書き出す: python hscale.py in.mps out.mps"""
import sys, numpy as np, highspy
src, dst = sys.argv[1], sys.argv[2]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(src)
lp = h.getLp()
A = lp.a_matrix_; n, m = lp.num_col_, lp.num_row_
start = np.array(A.start_); idx = np.array(A.index_); val = np.abs(np.array(A.value_))
col_of = np.repeat(np.arange(n), np.diff(start))
cs = np.ones(n); rs = np.ones(m)
for it in range(20):
    v = val * rs[idx] * cs[col_of]
    rmin = np.full(m, np.inf); rmax = np.zeros(m)
    np.minimum.at(rmin, idx, v); np.maximum.at(rmax, idx, v)
    ok = rmax > 0
    rs[ok] /= np.sqrt(rmin[ok] * rmax[ok])
    v = val * rs[idx] * cs[col_of]
    cmin = np.full(n, np.inf); cmax = np.zeros(n)
    np.minimum.at(cmin, col_of, v); np.maximum.at(cmax, col_of, v)
    ok = cmax > 0
    cs[ok] /= np.sqrt(cmin[ok] * cmax[ok])
p2 = lambda x: 2.0 ** np.round(np.log2(x))
rs = np.clip(p2(rs), 2.0 ** -10, 2.0 ** 10); cs = np.clip(p2(cs), 2.0 ** -10, 2.0 ** 10)
# 列の最大を 1 に近い 2 の冪に
v = val * rs[idx] * cs[col_of]
cmax = np.zeros(n); np.maximum.at(cmax, col_of, v)
ok = cmax > 0
cs[ok] /= p2(cmax[ok])
sv = np.array(A.value_) * rs[idx] * cs[col_of]
print("scaled |a| range", np.abs(sv).min(), np.abs(sv).max(), "col scale", cs.min(), cs.max(), "row scale", rs.min(), rs.max())
lp2 = highspy.HighsLp()
lp2.num_col_ = n; lp2.num_row_ = m
lp2.col_cost_ = np.array(lp.col_cost_) * cs
lp2.col_lower_ = np.array(lp.col_lower_) / cs; lp2.col_upper_ = np.array(lp.col_upper_) / cs
lp2.row_lower_ = np.array(lp.row_lower_) * rs; lp2.row_upper_ = np.array(lp.row_upper_) * rs
lp2.a_matrix_.format_ = A.format_; lp2.a_matrix_.start_ = A.start_; lp2.a_matrix_.index_ = A.index_; lp2.a_matrix_.value_ = sv
lp2.offset_ = lp.offset_
h2 = highspy.Highs(); h2.setOptionValue("output_flag", False); h2.passModel(lp2); h2.writeModel(dst)
