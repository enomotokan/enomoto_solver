import sys, highspy
mps, logf, tl = sys.argv[1:4]
h = highspy.Highs()
h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("time_limit", float(tl))
h.setOptionValue("log_file", logf); h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False)
for kv in sys.argv[4:]:
    k, v = kv.split("=")
    try: v = int(v)
    except ValueError:
        try: v = float(v)
        except ValueError: v = {"true": True, "false": False}.get(v, v)
    h.setOptionValue(k, v)
h.readModel(mps); h.run()
print(h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, h.getInfo().mip_dual_bound, h.getRunTime())
