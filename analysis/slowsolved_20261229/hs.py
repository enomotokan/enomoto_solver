"""HiGHS を 1 回だけ解き、最後に RES {json} を出す: python hs.py MPS 秒 スレッド [オプション=値 ...] (ログは標準出力。相対ギャップ 1e-4)"""
import json, sys, time
import highspy
a = sys.argv; h = highspy.Highs(); h.setOptionValue("time_limit", float(a[2])); h.setOptionValue("threads", int(a[3])); h.setOptionValue("mip_rel_gap", 1e-4)
for o in a[4:]:
    k, v = o.split("="); h.setOptionValue(k, v if v.isalpha() else float(v) if "." in v else int(v))
h.readModel(a[1]); t = time.perf_counter(); h.run(); t = time.perf_counter() - t; i = h.getInfo(); s = h.modelStatusToString(h.getModelStatus()).lower()
print("RES " + json.dumps(dict(status="time_limit" if s == "time limit reached" else s, objective=i.objective_function_value, bound=i.mip_dual_bound, nodes=i.mip_node_count, time=t)), flush=True)
