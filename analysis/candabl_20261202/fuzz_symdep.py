"""candabl 10 節: B+sym (`ENOMOTO_MIP_PRESOLVE_DEPEQ=y`) の誤答の確かめ用。scripts/mip_fuzz_symmetric.py の割り当て問題 (同じ機械の入れ替えの対称性) に、
ほかの等式の一次結合になっている等式 (従属な行) を足し、その行が機械の入れ替えの対称性を崩す (行の形では見えなくする) 問題を作って HiGHS と突き合わせる。
足す行: 負荷の等式 (w·x_m − y_m = 0) の 2 本を違う係数で足したもの (右辺 0)、または「ちょうど 1 台」の仕事の行 2 本を違う係数で足したもの。
y では対称性の検出がこの行を除いて見るので、元の問題では崩れて見える対称性を使う (nu25-pr12 と同じ形)。
使い方: [ENOMOTO_MIP_DEPDROP=0 ENOMOTO_MIP_PRESOLVE_DEPEQ=y] python fuzz_symdep.py 問題数 [開始seed] [大きさの倍率]"""
import random, sys, time
from pathlib import Path
src = open(Path(__file__).resolve().parents[2] / "scripts/mip_fuzz_symmetric.py").read().split("N = int(sys.argv[1])")[0]
exec(src)


def gen2(seed):
    lo, up, c, it, rows, rlo, rup = gen(seed)
    g = random.Random(10 ** 6 + seed)
    rows, rlo, rup = list(rows), list(rlo), list(rup)
    eq = [k for k in range(len(rows)) if rlo[k] == rup[k] and len(rows[k]) >= 2]
    for _ in range(g.randint(1, 3)):
        if len(eq) < 2:
            break
        a, b = g.sample(eq, 2)
        ka, kb = g.randint(1, 4), g.randint(5, 9)
        acc = {}
        for j, v in rows[a]:
            acc[j] = acc.get(j, 0.0) + ka * v
        for j, v in rows[b]:
            acc[j] = acc.get(j, 0.0) + kb * v
        r = [(j, v) for j, v in sorted(acc.items()) if v != 0.0]
        if r:
            rhs = ka * rlo[a] + kb * rlo[b]
            pos = g.randint(0, len(rows))
            rows.insert(pos, r); rlo.insert(pos, rhs); rup.insert(pos, rhs)
            eq = [k for k in range(len(rows)) if rlo[k] == rup[k] and len(rows[k]) >= 2]
    return lo, up, c, it, rows, rlo, rup


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen2(seed)
    hs, ho = highs(lp); os_, oo, x = ours(lp)
    hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    ok = (hmap == os_) and (hmap != 'optimal' or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if ok and x is not None:
        lo, up, c, it, rows, rlo, rup = lp
        ok = all(lo[j] - 1e-6 <= x[j] <= up[j] + 1e-6 and (not it[j] or abs(x[j] - round(x[j])) <= 1e-6) for j in range(len(lo))) and \
            all(rlo[k] - 1e-6 <= sum(v * x[j] for j, v in rows[k]) <= rup[k] + 1e-6 for k in range(len(rows)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo)
print("bad", bad, "of", N, "time %.1f" % (time.time() - t0))
