"""実行可能性の境目の小さな MIP を乱数で作り、当方の「実行不能」・最適値を HiGHS と突き合わせる (CUTINF・INFCHK_NOHEUR の検査用)。
    python3 fuzz_cutinf.py 問題数 [開始の種]
HiGHS と比べて足りない 2 つを補う:
- 全部の問題で、実行可能な点 x0 を先に決めた問題 (FEAS) と、x0 を破るよう右辺を 1 刻みだけずらした問題 (TIGHT、実行可能か不明) の両方を解く。
  FEAS で「実行不能」なら HiGHS に関係なく誤り。TIGHT は LP 緩和が通ってカットで閉じる問題が多く、根のカットの LP の実行不能に当たりやすい。
- 行は、等式のナップサック・被覆・大 M (1e2〜1e6)・一般整数を混ぜる。値は整数だけなので x0 は厳密に実行可能。
環境変数 ENOMOTO_MIP_LOG=1 を子の中で立て、CUTINF の「proved」「not proved」の数も出す。"""
import os, random, sys, tempfile
import highspy
from enomoto_solver import Model
inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    n, m = g.randint(6, 30), g.randint(3, 14)
    up = [float(g.choice([1, 1, 1, 2, 5, 20])) for _ in range(n)]
    it = [g.random() < 0.9 for _ in range(n)]
    x0 = [float(g.randint(0, int(u))) for u in up]
    c = [float(g.randint(-5, 9)) for _ in range(n)]
    rows, tight = [], []
    for _ in range(m):
        kind = g.randrange(4)
        js = g.sample(range(n), g.randint(3, min(n, 12)))
        if kind == 0:   # 等式のナップサック
            r = [(j, float(g.randint(2, 40) * g.choice([1, 1, 2]))) for j in js]
        elif kind == 1:  # 被覆・詰め込み
            r = [(j, 1.0) for j in js]
        elif kind == 2:  # 大 M
            r = [(j, float(g.randint(1, 9))) for j in js[:-1]] + [(js[-1], -float(round(10 ** g.uniform(2, 6))))]
        else:
            r = [(j, float(g.choice([-1, 1]) * g.randint(1, 15))) for j in js]
        a = sum(v * x0[j] for j, v in r)
        t = 0 if kind == 0 else g.randrange(3)
        d = float(g.choice([0, 0, 0, 1]))
        lo, hi = (a, a) if t == 0 else (a - d, inf) if t == 1 else (-inf, a + d)
        rows.append((r, lo, hi))
        s = float(g.choice([-1, 1])) if t == 0 else 1.0
        tight.append((r, lo + s, hi + s) if t == 0 else (r, lo + d + 1, hi) if t == 1 else (r, lo, hi - d - 1))
    k = g.randint(1, max(1, m // 2))
    pick = set(g.sample(range(m), k))
    return up, it, c, rows, [tight[i] if i in pick else rows[i] for i in range(m)]


def highs(up, it, c, rows):
    h = highspy.Highs()
    for o, v in (("output_flag", False), ("mip_rel_gap", 0.0), ("threads", 1), ("time_limit", 20.0)):
        h.setOptionValue(o, v)
    for j, u in enumerate(up):
        h.addVar(0.0, u); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    K = highspy.kHighsInf
    for r, l, u in rows:
        h.addRow(max(l, -K), min(u, K), len(r), [j for j, _ in r], [v for _, v in r])
    h.run()
    return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def ours(up, it, c, rows):
    M = Model()
    xs = [M.add_variable(int if i else float, 0.0, u) for u, i in zip(up, it)]
    M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in rows:
        e = sum(v * xs[j] for j, v in r)
        M.add_constraint(e == l if l == u else e >= l if l > -inf else e <= u)
    s = M.solve(threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), mip_rel_gap=0.0, time_limit=30.0)
    return s.status, s.objective


N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0
os.environ["ENOMOTO_MIP_LOG"] = "1"
log = tempfile.TemporaryFile(mode="w+", errors="replace")
keep = os.dup(2); os.dup2(log.fileno(), 2)
bad = ninf = other = 0
for seed in range(st, st + N):
    up, it, c, feas, tight = gen(seed)
    for name, rows in (("FEAS", feas), ("TIGHT", tight)):
        hs, hz = highs(up, it, c, rows)
        s, z = ours(up, it, c, rows)
        ninf += s == "infeasible"
        ok = s == "infeasible" and hs == "Infeasible" and name != "FEAS" or s == "optimal" and hs == "Optimal" and abs(z - hz) <= 1e-6 * (1 + abs(hz))
        if not ok:
            bad += 1
            if bad <= 10: print("seed", seed, name, "ours", s, z, "highs", hs, hz, flush=True)
os.dup2(keep, 2); log.seek(0); t = log.read()
cut = [l for l in t.splitlines() if "CUTINF:" in l]
print(f"bad {bad} of {2 * N} (当方の実行不能 {ninf}、CUTINF で根を閉じた {sum('; proved' in l for l in cut)}、確かめられず {sum('not proved' in l for l in cut)}、カットの LP の実行不能 {t.count('LP status Infeasible')}、INFCHK {t.count('INFCHK:')})")
