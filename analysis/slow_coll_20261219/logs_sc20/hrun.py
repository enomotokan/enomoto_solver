import sys, time, highspy
mps, th, tl, logf = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
h = highspy.Highs()
h.setOptionValue("log_file", logf); h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False)
h.setOptionValue("time_limit", tl); h.setOptionValue("threads", th); h.setOptionValue("random_seed", 0)
h.readModel(mps)
t = time.time(); h.run(); w = time.time() - t
i = h.getInfo()
print(h.modelStatusToString(h.getModelStatus()), round(w, 1), i.objective_function_value, i.mip_dual_bound, i.mip_node_count)
