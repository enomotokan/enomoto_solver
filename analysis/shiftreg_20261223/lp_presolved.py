"""shiftreg2-7 の前処理後の問題 (ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3 で書き出した MPS) の LP の緩和を、HiGHS と当方の LP の経路で解く。
    python3 lp_presolved.py 前処理後.mps        (LPS=simplex|ipm_crossover|auto で当方の解法、LOG=1 でログ)"""
import os, sys, time
import highspy
import numpy as np
f = sys.argv[1]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f)
lp = h.getLp(); c = np.array(lp.col_cost_); lb = np.array(lp.col_lower_); ub = np.array(lp.col_upper_)
print("列", lp.num_col_, "行", lp.num_row_, "|c| 最大 %.3e 最小 (0 以外) %.3e" % (np.abs(c).max(), np.abs(c[c != 0]).min()), "固定列", int((lb == ub).sum()))
n = lp.num_col_
h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
t = time.time(); h.run()
print("HiGHS LP:", h.modelStatusToString(h.getModelStatus()), "%.10e" % h.getInfo().objective_function_value, "%.2fs" % (time.time() - t))
out = f.replace(".mps", "_lp.mps"); h.writeModel(out)
from enomoto_solver import Model
M = Model(); M.read_model(out)
t = time.time(); s = M.solve(lp_solver=os.environ.get("LPS", "auto"), log=bool(os.environ.get("LOG")), time_limit=120)
print("当方 LP:", s.status, s.objective, "%.2fs" % (time.time() - t))
