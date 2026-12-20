# 使い方: mkcut.py <元の mps> <出力 mps>
# 目的関数の行を「目的値 <= 暫定解 - 刻み」(-1000 * sum C <= -1000 * 本数、つまり sum C >= 本数) の行として足した MPS を書く。
# 列の固定ではなく行として与えたとき、presolve が各 C = 1 を導けるかを見る。
import sys, highspy, numpy as np
src, dst = sys.argv[1:3]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(src)
lp = h.getLp()
js = [j for j in range(lp.num_col_) if lp.col_cost_[j] != 0.0]
h.addRow(float(len(js)), highspy.kHighsInf, len(js), np.array(js, dtype=np.int32), np.ones(len(js)))
h.writeModel(dst); print(len(js), "列の和 >=", len(js))
