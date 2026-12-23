"""shiftreg2-7 の not_solved の調べ (2026-12-23、HEAD5 の依頼)。python3 check.py [lp|mip] [秒]
lp: LP の緩和 (整数を外す) を HiGHS と当方で解く。mip: HiGHS で MIP を解く (最適値・下界)。"""
import os, sys, time
from pathlib import Path
import highspy
ROOT = Path(__file__).resolve().parents[2]
mps = str(ROOT / ".miplib_cache/shiftreg2-7.mps")
what = sys.argv[1] if len(sys.argv) > 1 else "lp"
tl = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(mps)
lp = h.getLp()
if what == "lp":
    n = lp.num_col_
    h.changeColsIntegrality(n, list(range(n)), [highspy.HighsVarType.kContinuous] * n)
    t = time.time(); h.run()
    print("HiGHS LP:", h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, round(time.time() - t, 2), "s", flush=True)
    out = str(ROOT / "analysis/shiftreg_20261223/shiftreg2-7_lp.mps")
    h.writeModel(out)
    from enomoto_solver import Model
    M = Model(); M.read_model(out) if hasattr(M, "read_model") else None
    t = time.time(); s = M.solve(log=bool(os.environ.get("LOG")), time_limit=tl)
    print("ours LP:", s.status, s.objective, round(time.time() - t, 2), "s")
else:
    h.setOptionValue("time_limit", tl); h.setOptionValue("threads", 1)
    t = time.time(); h.run(); info = h.getInfo()
    print("HiGHS MIP:", h.modelStatusToString(h.getModelStatus()), "obj", info.objective_function_value, "bound", info.mip_dual_bound, "nodes", info.mip_node_count, round(time.time() - t, 1), "s")
