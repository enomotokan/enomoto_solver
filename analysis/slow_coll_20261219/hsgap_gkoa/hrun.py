import sys, highspy
h=highspy.Highs(); h.setOptionValue("threads",int(sys.argv[2])); h.setOptionValue("time_limit",600.0)
h.setOptionValue("log_file",sys.argv[3]); h.setOptionValue("mip_rel_gap",1e-4)
h.readModel(sys.argv[1]); h.run(); print(h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, h.getInfo().mip_node_count)
