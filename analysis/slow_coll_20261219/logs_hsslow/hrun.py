import sys, highspy
mps, logf = sys.argv[1:3]
h = highspy.Highs()
h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("time_limit", float(sys.argv[3]) if len(sys.argv) > 3 else 600.0)
h.setOptionValue("log_file", logf); h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False)
h.readModel(mps); h.run()
print(h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, h.getRunTime())
