"""当方の既定で解いて、元の列の解を書く: python3 sol.py <MPS> <出力 .x> <秒> <スレッド>"""
import sys, json; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python")); import numpy as np
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[1])); q = m.solve(None, False, float(sys.argv[3]), 1e-4, None, int(sys.argv[4]))
x = next((q[k] for k in ("x", "solution", "values", "primal") if k in q and q[k] is not None), None)
print(json.dumps(dict(problem=Path(sys.argv[1]).stem, status=str(q["status"]), obj=q["objective"], bound=q.get("bound"), n=None if x is None else len(x))))
if x is not None: np.savetxt(sys.argv[2], np.asarray(x), fmt="%.17g")
