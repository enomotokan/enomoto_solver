import sys, highspy
mps, logf, th = sys.argv[1:4]
h = highspy.Highs()
h.setOptionValue("threads", int(th)); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("time_limit", 600.0)
h.setOptionValue("log_file", logf); h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False)
h.readModel(mps); h.run()
print(h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, h.getRunTime(), h.getInfo().mip_node_count)
