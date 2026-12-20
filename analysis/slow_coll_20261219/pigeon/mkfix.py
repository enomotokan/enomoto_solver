# 使い方: mkfix.py <元の mps> <出力 mps>
# 目的関数に係数を持つ列 (C#、10 本・13 本) を全部 1 に固定した MPS を書く (暫定解 -9000 より良い解があるかの判定問題)。
import sys, highspy
src, dst = sys.argv[1:3]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(src)
lp = h.getLp()
js = [j for j in range(lp.num_col_) if lp.col_cost_[j] != 0.0]
for j in js: h.changeColBounds(j, 1.0, 1.0)
h.writeModel(dst); print(len(js), "列を 1 に固定")
