"""HiGHS の前処理の後の問題を書く: python -I hpre.py 入力.mps 出力.mps"""
import highspy, sys
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); h.presolve()
g = highspy.Highs(); g.setOptionValue("output_flag", False); lp = h.getPresolvedLp(); lp.col_names_ = []; lp.row_names_ = []; g.passModel(lp); g.writeModel(sys.argv[2])
print(sys.argv[2], lp.num_row_, lp.num_col_, sum(1 for t in lp.integrality_ if t == highspy.HighsVarType.kInteger), "offset", lp.offset_)
