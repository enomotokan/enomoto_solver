"""1 回だけ解いて JSON を 1 行出す: w.py 版の置き場 MPS 秒 スレッド mip|lp。引数は既定のまま (相対ギャップも既定の 0)。読み込みは秒に入れない。"""
import hashlib, json, math, os, resource, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/python")
import enomoto_solver
from enomoto_solver import _core, benchmark_highs as bh
assert enomoto_solver.__file__.startswith(sys.argv[1] + "/") and _core.__file__.startswith(sys.argv[1] + "/")
m, _, _, _ = bh._read_our_model(Path(sys.argv[2])); r0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
t = time.perf_counter(); q = m.solve(None, False, float(sys.argv[3]), None, None, int(sys.argv[4])); t = time.perf_counter() - t
f = lambda v: None if v is None or not math.isfinite(v) or abs(v) >= 1e29 else v  # noqa: E731
print(json.dumps(dict(status=q["status"], obj=f(q["objective"]), bound=f(q.get("best_bound")), nodes=q.get("nodes"), time=round(t, 4), rss0=r0, rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, so=hashlib.md5(open(_core.__file__, "rb").read()).hexdigest()[:8])), flush=True)
os._exit(0)
