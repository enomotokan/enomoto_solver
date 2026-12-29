"""HiGHS 1.16.1 の双対単体 (前処理なし・1T) の段ごとの秒と FTRAN・BTRAN の種類ごとの密度: python3 hsanal.py <LP の MPS> <秒>。highs_analysis_level = 8 (時間) + 2 (密度)"""
import sys, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", True); h.readModel(sys.argv[1])
for k, v in dict(presolve="off", solver="simplex", simplex_strategy=1, threads=1, time_limit=float(sys.argv[2]), highs_analysis_level=10).items(): h.setOptionValue(k, v)
h.run(); print("ITERS", h.getInfo().simplex_iteration_count)
