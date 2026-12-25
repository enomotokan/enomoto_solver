"""HiGHS (1T、種 s) の改善解を 1 つずつ書き出す: python3 highs_sols.py <問題> <種> <秒> <出力の前置き>。当方の ENOMOTO_MIP_START_FILE に渡すため"""
import sys, highspy
from pathlib import Path
p, s, tl, pre = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
h = highspy.Highs(); h.setOptionValue("threads", 1); h.setOptionValue("random_seed", s); h.setOptionValue("time_limit", tl)
h.readModel(str(Path(__file__).resolve().parents[2] / ".miplib_cache" / f"{p}.mps")); k = [0]
def cb(e):
    d = e.data_out; f = f"{pre}_{k[0]}.sol"; open(f, "w").write("\n".join(repr(float(v)) for v in d.mip_solution) + "\n")
    print("SOL", k[0], d.objective_function_value, round(d.running_time, 1), f, flush=True); k[0] += 1
h.cbMipImprovingSolution.subscribe(cb); h.run()
