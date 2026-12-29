"""1 走: log1.py 問題(または mps) 秒 スレッド 名前 → logs/名前.log (標準エラー)、logs/名前.json、logs/名前.x (解、元の列順)"""
import sys, time, json, os
sys.path.insert(0, os.environ.get("P20_PY", "/home/user/p20/hs"))
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
p, tl, th, nm = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
mps = p if "/" in p else f"/home/user/p20/mps/{p}.mps.gz"
m, _, _, _ = bh._read_our_model(Path(mps)); t = time.perf_counter()
q = m.solve(None, False, tl, 1e-4, None, th); t = time.perf_counter() - t
x = next((q[k] for k in ("x", "solution", "values", "primal") if k in q and q[k] is not None), None)
r = {k: v for k, v in q.items() if not hasattr(v, "__len__") or isinstance(v, str)}
r["wall"] = t; r["keys"] = list(q)
json.dump(r, open(f"/home/user/p20/logs/{nm}.json", "w"), default=str)
if x is not None: open(f"/home/user/p20/logs/{nm}.x", "w").write("\n".join(repr(float(v)) for v in x))
print(nm, r.get("status"), r.get("objective"), r.get("best_bound"), r.get("nodes"), round(t, 1))
