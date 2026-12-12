"""analysis/prelcg_20261206/fuzz_rcbig.py (EwwjY) の問題で、スレッド数と回数を決めて回す: python analysis/bigbound_20261207/rcbig_t.py スレッド数 回数 種... [big]
元の台本は Model.solve にスレッド数を渡さないので、既定のスレッド数 (この機械で 2) で解き、回すたびに道筋が変わる。ここでは threads を渡す。
種ごとに、誤答の回数 / 回した回数と、こちらの値の内訳を出す。"""
import sys
from collections import Counter
src = open(__import__("os").path.join(__import__("os").path.dirname(__file__), "../prelcg_20261206/fuzz_rcbig.py")).read().split("N = int(sys.argv[1])")[0]
g = {}
exec(src, g)
T = int(sys.argv[1]); R = int(sys.argv[2])
args = sys.argv[3:]
g["BIG"] = "big" in args
seeds = [int(a) for a in args if a != "big"]
Model = g["Model"]
def ours_t(lp):
    lo, up, c, it, rows, rlo, rup = lp
    inf = float("inf")
    big = g["random"].Random(hash(tuple(c)) & 0xffff)
    M = Model(); xs = [M.add_variable(int, lo[j], up[j] if up[j] < inf or not g["BIG"] or big.random() < 0.5 else 9.2e17) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=T, log=bool(int(__import__("os").environ.get("RC_LOG", "0"))))
    return s.status, s.objective
tot = 0
for s in seeds:
    lp = g["gen"](s)
    hs, ho = g["highs"](lp)
    cnt = Counter(); nbad = 0
    for _ in range(R):
        st, ov = ours_t(lp)
        cnt[(st, ov)] += 1
        if not (st == "optimal" and hs == "Optimal" and abs(ho - ov) <= 1e-6 * (1 + abs(ho))):
            nbad += 1
    tot += nbad
    print(f"seed {s} threads {T}: bad {nbad}/{R} highs {hs} {ho} ours {dict(cnt)}", flush=True)
print("total bad", tot)
