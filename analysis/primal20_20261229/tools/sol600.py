"""4T・600 秒で解いて、元の列の解を .x に書く: sol600.py 版 MPS 出力"""
import sys, json; from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/python"); import numpy as np
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[2])); q = m.solve(None, False, 600.0, 1e-4, None, 4)
x = next((q[k] for k in ("x", "solution", "values", "primal") if k in q and q[k] is not None), None)
print(q["status"], q["objective"], None if x is None else len(x)); np.savetxt(sys.argv[3], np.asarray(x), fmt="%.17g")
