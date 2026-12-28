"""書き出した LP を HiGHS の双対単体法で、書き出した基底から・基底なしから解く: python3 hwarm.py <LP の前の部分>"""
import sys, highspy
B = highspy.HighsBasisStatus; pre = sys.argv[1]
L = open(pre + ".bas").read().split("\n"); b = set(map(int, L[1].split())); x = list(map(float, L[2].split()))
for mode in ("warm", "cold", "cold_presolve"):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("solver", "simplex"); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 60.); h.setOptionValue("presolve", "on" if mode == "cold_presolve" else "off"); h.readModel(pre + ".mps"); lp = h.getLp(); n = lp.num_col_
    if mode == "warm":
        A = lp.a_matrix_; act = [0.] * lp.num_row_
        for j in range(n):
            for k in range(A.start_[j], A.start_[j + 1]): act[A.index_[k]] += A.value_[k] * x[j]
        st = lambda l, u, v: B.kLower if abs(v - l) <= abs(u - v) else B.kUpper
        g = highspy.HighsBasis(); g.valid = True
        g.col_status = [B.kBasic if j in b else st(lp.col_lower_[j], lp.col_upper_[j], x[j]) for j in range(n)]
        g.row_status = [B.kBasic if n + i in b else st(lp.row_lower_[i], lp.row_upper_[i], act[i]) for i in range(lp.num_row_)]; print("setBasis", h.setBasis(g), end=" ")
    h.run(); i = h.getInfo(); print(mode, h.getModelStatus(), i.simplex_iteration_count, f"{h.getRunTime():.1f}s {i.objective_function_value:.8g}", flush=True)
