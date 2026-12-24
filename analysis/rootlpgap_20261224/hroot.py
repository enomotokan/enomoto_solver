"""HiGHS の根の終わりの下界 (mip_max_nodes=1、1 スレッド、120 秒)。python3 hroot.py 問題"""
import json, sys, highspy
from pathlib import Path
p = sys.argv[1]; h = highspy.Highs(); [h.setOptionValue(k, v) for k, v in (("output_flag", False), ("threads", 1), ("mip_max_nodes", 1), ("time_limit", 120.0))]
assert h.readModel(str(Path(__file__).resolve().parents[2] / ".miplib_cache" / f"{p}.mps")) != highspy.HighsStatus.kError; h.run(); i = h.getInfo()
print(json.dumps({"problem": p, "hroot": i.mip_dual_bound, "nodes": i.mip_node_count, "status": h.modelStatusToString(h.getModelStatus()), "sec": round(h.getRunTime(), 1)}), flush=True)
