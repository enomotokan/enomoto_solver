"""glass4 に「目的 <= 1.21e9」の行を足した問題を書く (HiGHS の objective_bound は MIP では捨てられるので、同じ打ち切り値を両方に渡す代わり)。
python3 mkglass4ub.py <元の.mps> <出力の.mps>"""
import sys, highspy, numpy as np
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); lp = h.getLp()
c = np.array(lp.col_cost_); j = np.flatnonzero(c)
assert lp.sense_ == highspy.ObjSense.kMinimize and lp.offset_ == 0, (lp.sense_, lp.offset_)
h.addRow(-highspy.kHighsInf, 1.21e9, len(j), j.astype(np.int32), c[j]); h.writeModel(sys.argv[2])
print("行", h.getNumRow(), "目的の非零", len(j), "係数", c[j].min(), c[j].max())
