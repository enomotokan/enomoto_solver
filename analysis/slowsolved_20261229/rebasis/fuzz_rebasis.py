"""全体の尺度の解き直しを毎回のように通す fuzz: python3 fuzz_rebasis.py 問題数 [開始seed] [倍率]
scripts/mip_fuzz_components.py の問題 (2〜5 成分) に、最適値を打ち消す定数を目的に足す (全体の値が成分の値より小さくなり、成分が全体の尺度で解き直される)。
比べ方も同じ (状態・最適値・実行可能性を HiGHS と)。値を渡した回数は ENOMOTO_MIP_LOG=1 の出力の「COMPSPLIT REBASIS:」の行を数える。"""
import os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import mip_fuzz_components as C
from enomoto_solver import Model
inf = float("inf"); N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
def ours(lp, k):
    lo, up, c, it, rows, rlo, rup = lp; M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(a * x for a, x in zip(c, xs)) + k)
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l); continue
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, log=False, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")))
    return s.status, s.objective, [x.value for x in xs] if s.status == "optimal" else None
bad, t0, stat = 0, time.time(), {}
for seed in range(start, start + N):
    lp = C.gen(seed); hs, ho = C.highs(lp); h = hs.lower(); k = 0.5 - ho if h == "optimal" else 0.0
    s, o, x = ours(lp, k); stat[h] = stat.get(h, 0) + 1
    if h != s or (h == "optimal" and (abs(o - 0.5) > 1e-6 * (1 + abs(ho)) or not C.feasible(lp, x))):
        bad += 1; print("seed", seed, "highs", hs, ho, "ours", s, o, "constant", k, flush=True)
print("bad", bad, "of", N, "statuses", stat, "time %.1f" % (time.time() - t0))
