"""HiGHS 1.16.1 の素の走 (1T): ログの表を 0.3 秒おきに出し、(秒 ノード 界 解) を標準出力へ。python3 hrun.py 問題.mps 秒"""
import sys, highspy, json
h = highspy.Highs(); h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(sys.argv[2])); h.setOptionValue("mip_min_logging_interval", .3)
def cb(e): d = e.data_out; print("H", f"{d.running_time:.2f} {d.mip_node_count} {d.mip_dual_bound:.12g} {d.mip_primal_bound:.12g}", flush=True)
h.cbMipLogging += cb; h.readModel(sys.argv[1]); h.run(); i = h.getInfo(); print(json.dumps(dict(status=str(h.getModelStatus()), bound=i.mip_dual_bound, objective=i.objective_function_value, nodes=i.mip_node_count, time=h.getRunTime())))
