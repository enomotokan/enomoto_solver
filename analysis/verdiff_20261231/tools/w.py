"""1 回だけ解いて JSON を 1 行出す: w.py 版の作業木 MPS 秒 スレッド。相対ギャップ 1e-4。読み込みは時間に入れない。"""
import json, math, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/python")
import enomoto_solver
from enomoto_solver import benchmark_highs as bh
assert enomoto_solver.__file__.startswith(sys.argv[1] + "/")
m, _, _, _ = bh._read_our_model(Path(sys.argv[2])); t = time.perf_counter(); q = m.solve(None, False, float(sys.argv[3]), 1e-4, None, int(sys.argv[4])); t = time.perf_counter() - t
f = lambda v: None if v is None or not math.isfinite(v) or abs(v) >= 1e29 else v  # noqa: E731
print(json.dumps(dict(status=q["status"], obj=f(q["objective"]), bound=f(q["best_bound"]), nodes=q["nodes"], time=t)))
