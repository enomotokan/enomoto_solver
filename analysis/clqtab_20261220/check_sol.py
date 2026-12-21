"""mps と sol (名前 値、書かれていない列は 0) から、目的値・行と境界の最大の破れ・整数性を出す"""
import sys, highspy, numpy as np
mps, sol = sys.argv[1], sys.argv[2]
h = highspy.Highs(); h.silent(); h.readModel(mps)
lp = h.getLp()
names = list(lp.col_names_)
idx = {n: i for i, n in enumerate(names)}
x = np.zeros(lp.num_col_)
for l in open(sol):
    t = l.split()
    if len(t) >= 2 and not t[0].startswith("="):
        x[idx[t[0]]] = float(t[1])
ig = np.array([int(v) for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(lp.num_col_)
ROUND = len(sys.argv) > 3
x = np.where(ig != 0, np.round(x), x) if ROUND else x
obj = float(np.dot(lp.col_cost_, x)) + lp.offset_
a = lp.a_matrix_
st, ix, va = np.array(a.start_), np.array(a.index_), np.array(a.value_)
cols = np.repeat(np.arange(lp.num_col_), np.diff(st))
act = np.bincount(ix, weights=va * x[cols], minlength=lp.num_row_)
rv = np.maximum(np.array(lp.row_lower_) - act, act - np.array(lp.row_upper_)).max()
bv = np.maximum(np.array(lp.col_lower_) - x, x - np.array(lp.col_upper_)).max()
ig = np.array([int(v) for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(lp.num_col_)
iv = float(np.abs(x - np.round(x))[ig != 0].max()) if (ig != 0).any() else 0.0
print(f"obj {obj} row_viol {rv:.3g} bound_viol {bv:.3g} int_viol {iv:.3g} nonzero {int((x != 0).sum())}")
lo_, up_ = np.array(lp.row_lower_), np.array(lp.row_upper_)
viol = np.maximum(lo_ - act, act - up_)
amax = np.zeros(lp.num_row_); np.maximum.at(amax, ix, np.abs(va))
order = np.argsort(-viol)[:8]
for i in order:
    print("row", lp.row_names_[i] if len(lp.row_names_) else i, "viol", viol[i], "act", act[i], "lo", lo_[i], "up", up_[i], "max|a|", amax[i], "rel", viol[i] / max(1.0, abs(up_[i]) if np.isfinite(up_[i]) else abs(lo_[i])))
print("viol > 1e-6:", int((viol > 1e-6).sum()), " rel(viol/max(1,|rhs|)) > 1e-6:", int((viol / np.maximum(1.0, np.where(np.isfinite(up_), np.abs(up_), np.abs(lo_))) > 1e-6).sum()))
print("係数の大きさ: max", np.abs(va).max(), "min", np.abs(va[va != 0]).min(), " 目的の係数 max", np.abs(np.array(lp.col_cost_)).max())
