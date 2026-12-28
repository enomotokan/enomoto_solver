"""素の HiGHS (highspy) で 300 秒 1 スレッド: python3 hlong.py 問題.mps"""
import sys, highspy, json
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 300.); h.readModel(sys.argv[1]); h.run(); i = h.getInfo()
print(json.dumps(dict(version=h.version(), status=str(h.getModelStatus()), objective=i.objective_function_value, bound=i.mip_dual_bound, nodes=i.mip_node_count, time=h.getRunTime())))
