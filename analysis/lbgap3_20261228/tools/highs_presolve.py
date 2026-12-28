"""HiGHS 1.16.1 の前処理の後の問題を MPS に書き出す (下界の 3 問、2026-12-28)。使い方: python3 highs_presolve.py 入力.mps 出力.mps [presolve_rule_off]
規則を切ったときの 2 値の列の数を見るときは 3 つ目に bit を渡す (15 = probing は 32768、20 = 双対の固定の probing は 1048576)。"""
import sys, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False)
if len(sys.argv) > 3: h.setOptionValue("presolve_rule_off", int(sys.argv[3]))
h.readModel(sys.argv[1]); h.presolve(); pm = h.getPresolvedLp()
g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(pm); g.writeModel(sys.argv[2])
print(pm.num_row_, pm.num_col_, sum(1 for t in pm.integrality_ if t == highspy.HighsVarType.kInteger), "offset", pm.offset_)
