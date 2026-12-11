"""HiGHS の前処理の規則を 1 つずつ切り (presolve_rule_off = 1 << b)、前処理の後の大きさと LP 緩和の値を出す (どの規則が LP を強めるかの切り分け)。
使い方: python hrules.py MPS [b ...] (b を省けば 0〜19)"""
import sys, time, highspy
mps = sys.argv[1]
bits = [int(x) for x in sys.argv[2:]] or list(range(20))
for b in [-1] + bits:
    h = highspy.Highs(); h.setOptionValue("output_flag", False)
    if b >= 0: h.setOptionValue("presolve_rule_off", 1 << b)
    h.readModel(mps); t = time.time(); h.presolve(); tp = time.time() - t
    lp = h.getPresolvedLp()
    h2 = highspy.Highs(); h2.setOptionValue("output_flag", False); h2.passModel(lp); h2.setOptionValue("solve_relaxation", True); h2.run()
    print(f"rule_off {b}: rows {lp.num_row_} cols {lp.num_col_} nnz {lp.a_matrix_.index_.__len__()} LP {h2.getInfo().objective_function_value + 0:.4f} presolve {tp:.1f}s", flush=True)
