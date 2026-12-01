import highspy, sys
f, nodes, cut = sys.argv[1], int(sys.argv[2]), sys.argv[3]
h = highspy.Highs()
h.setOptionValue("threads", 1); h.setOptionValue("random_seed", 1)
h.readModel(f)
h.setOptionValue("mip_max_nodes", nodes); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("time_limit", 400.0)
if cut != "-": h.setOptionValue("objective_bound", float(cut))
h.run(); i=h.getInfo(); print("RES", i.mip_dual_bound, i.objective_function_value, i.mip_node_count)
