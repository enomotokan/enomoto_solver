"""HiGHS (highspy) の MIP の前処理をかけ、縮んだ問題の LP 緩和を MPS に書く: python hpre.py <元の MPS> <出力の MPS>。大きさを 1 行の JSON で出す"""
import json, sys, time, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 600.0)
h.readModel(sys.argv[1]); o = h.getLp(); t = time.time(); st = h.presolve(); s = time.time() - t; lp = h.getPresolvedLp()
print(json.dumps({"n0": o.num_col_, "m0": o.num_row_, "nz0": len(o.a_matrix_.index_), "n": lp.num_col_, "m": lp.num_row_, "nz": int(lp.a_matrix_.start_[lp.num_col_]) if lp.num_col_ else 0, "presolve": str(h.getModelPresolveStatus()), "secs": round(s, 1)}))
if lp.num_col_ and lp.num_row_:
    lp.integrality_ = []; g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(lp); g.writeModel(sys.argv[2])
