"""1 問を readModel で読んで解き、最後の行に RESULT {json} を出す: solve1.py MPS 秒 スレッド"""
import json, sys, time
from enomoto_solver import Model
m = Model(); m.readModel(sys.argv[1]); t = time.time()
s = m.solve(time_limit=float(sys.argv[2]), threads=int(sys.argv[3]))
d = {"st": s.status, "obj": s.objective, "secs": round(time.time() - t, 2)}
for k in ("mip_dual_bound", "best_bound", "dual_bound", "bound", "mip_gap", "gap", "node_count", "nodes"):
    v = getattr(s, k, None)
    if v is not None and not callable(v):
        d[k] = v
print("RESULT", json.dumps(d), flush=True)
