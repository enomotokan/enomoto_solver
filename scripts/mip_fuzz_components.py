"""連結成分に分かれる乱数の MIP で、HiGHS と最適値を突き合わせる (python scripts/mip_fuzz_components.py 問題数 [開始seed] [倍率])。
成分分解 `ENOMOTO_MIP_COMPSPLIT` (2026-12-01 に既定化) (src/mip/compsplit.rs、analysis/components_20261201) の正しさを確かめる用。

mip_fuzz_vs_highs.py の乱数問題と mip_fuzz_symmetric.py の割り当て問題 (倍率つき) を 2〜5 個、列をずらして並べる (行は
ブロックをまたがない)。確率 1/3 で同じブロックをもう 1 つ (列の順を入れ替えて) 並べ、同型の成分を作る。比べるのは状態と
最適値と、返った解の実行可能性。環境変数はそのまま子に渡る (成分分解は既定で入る。`ENOMOTO_MIP_COMPSPLIT=d` などで値の文字を付けて回せる)。
`FUZZ_THREADS=k` で求解のスレッド数を渡す (既定は Model.solve の既定)。"""
import os
import random
import sys
import time
from pathlib import Path

import highspy
from enomoto_solver import Model

inf = float('inf')
HERE = Path(__file__).resolve().parent


def load_gen(name, argv):
    """台本 `name` の `gen` だけを読み込む (台本の本体の計測は走らせない)。"""
    src = (HERE / name).read_text(encoding="utf-8")
    src = src[: src.index("\ndef highs(")]
    ns = {"__name__": "gen_" + name, "__file__": str(HERE / name)}  # __file__: 読み込む台本が scripts/ の highs_ver を探すのに使う
    old = sys.argv
    sys.argv = argv
    try:
        exec(compile(src, name, "exec"), ns)
    finally:
        sys.argv = old
    return ns["gen"]


SCALE = int(sys.argv[3]) if len(sys.argv) > 3 else 1
GEN_RAND = load_gen("mip_fuzz_vs_highs.py", ["x"])
GEN_SYM = load_gen("mip_fuzz_symmetric.py", ["x", "0", "0", str(SCALE)])


def permute(lp, g):
    lo, up, c, it, rows, rlo, rup = lp
    n = len(lo)
    q = list(range(n))
    g.shuffle(q)  # 新しい列 q[j] <- 古い列 j
    inv = [0] * n
    for j in range(n):
        inv[q[j]] = j
    pick = lambda v: [v[inv[k]] for k in range(n)]
    return pick(lo), pick(up), pick(c), pick(it), [[(q[j], a) for j, a in r] for r in rows], rlo, rup


def gen(seed):
    g = random.Random(seed * 7919 + 13)
    blocks = []
    for _ in range(g.randint(2, 5)):
        s = g.randrange(10**6)
        blocks.append(GEN_SYM(s) if g.random() < 0.5 else GEN_RAND(s))
    if g.random() < 1 / 3:
        b = blocks[g.randrange(len(blocks))]
        blocks.append(permute(b, g) if g.random() < 0.5 else b)
    g.shuffle(blocks)
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    for b in blocks:
        off = len(lo)
        lo += b[0]; up += b[1]; c += b[2]; it += b[3]
        rows += [[(j + off, a) for j, a in r] for r in b[4]]
        rlo += b[5]; rup += b[6]
    return lo, up, c, it, rows, rlo, rup


def highs(lp):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(lp):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, log=False, threads=int(os.environ.get("FUZZ_THREADS") or os.environ.get("ENOMOTO_MIP_THREADS") or 0) or None)
    return s.status, s.objective, [x.value for x in xs] if s.status == "optimal" else None


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp
    for j, v in enumerate(x):
        if v < lo[j] - tol or v > up[j] + tol or (it[j] and abs(v - round(v)) > tol):
            return False
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if a < l - tol * (1 + abs(l if l > -inf else 0)) or a > u + tol * (1 + abs(u if u < inf else 0)):
            return False
    return True


def main():
    N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0; t0 = time.time(); stat = {}
    for seed in range(start, start + N):
        lp = gen(seed)
        hs, ho = highs(lp); os_, oo, x = ours(lp)
        hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
        stat[hmap] = stat.get(hmap, 0) + 1
        ok = (hmap == os_) and (hmap != 'optimal' or (abs(ho - oo) <= 1e-6 * (1 + abs(ho)) and feasible(lp, x)))
        if not ok:
            bad += 1
            if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
    print("bad", bad, "of", N, "statuses", stat, "time %.1f" % (time.time() - t0))


if __name__ == "__main__":
    main()
