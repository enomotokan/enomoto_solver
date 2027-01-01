"""4 スレッドで 1 回だけ解いて JSON を 1 行出す: python3 worker.py MPS 秒 U|- 打ち切り|-
U があれば行「目的 <= U」(最大化なら >=) を足す。読み込みは秒に入れない。"""
import json, sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
sys.path.insert(0, str(Path(__file__).resolve().parent)); from objrow import objrow
mps, tl, U, row = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4] == "row"
m, _, _, names = bh._read_our_model(Path(mps))
if U != "-" and row:
    c, k, mx = objrow(mps); ix = {n: j for j, n in enumerate(names)}
    m.add_constraint([(ix[n], float(a)) for n, a in c.items()], ">=" if mx else "<=", float(U) - float(k))
print("BOUNDTRY: solve start", file=sys.stderr, flush=True)
nl = int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] != "-" else None
t = time.perf_counter(); q = m.solve(None, False, tl, 1e-4, nl, 4); t = time.perf_counter() - t
f = lambda v: v if isinstance(v, (int, float)) and abs(v) < 1e29 else None  # noqa: E731
print(json.dumps(dict(status=q["status"], objective=f(q["objective"]), bound=f(q["best_bound"]), nodes=q["nodes"], time=round(t, 3))))
