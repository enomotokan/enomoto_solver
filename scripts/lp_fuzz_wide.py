"""係数の範囲の広い小さな LP・MIP を乱数で作り、HiGHS と状態・最適値を突き合わせる (analysis/lpstall_20261223、`ENOMOTO_T_PRICE_DROP` の検査用)。

使い方: python3 scripts/lp_fuzz_wide.py 問題数 [開始の種] [lp|mip]
- 環境変数 WIDE_SOLVER (LP の解き方、既定 simplex)・WIDE_THREADS (LP のスレッド数)。
- 行の大きさ: 1 割〜半分の行に、1e3〜1e7 の係数を 1〜3 個混ぜる (大 M の形 `Σ a x <= M y` と、列の尺度の違う均衡式)。残りは 1 桁の係数。
- 必ず実行可能な点を 1 つ決めてから右辺を作る。点と係数は 1/8 の倍数なので行の値は倍精度で厳密 (丸めた右辺のせいで実行不能になる問題を混ぜない)。
  だから「実行不能」と答えたら誤り。境界は全部有限。
- HiGHS は前処理ありと、前処理なし・許容 1e-9 の 2 通り。当方の最適値がどちらとも相対 1e-6 (+ 大きな係数の許容の分) で合わなければ、
  当方の点を元の行で確かめる。破れている、どちらかの HiGHS の確かめた点より悪い、解けたと言わない、のどれかなら bad。
"""
import math, os, random, sys
import highspy
from enomoto_solver import Model

inf = float("inf")


def gen(seed, mip):
    g = random.Random(seed)
    n, m = g.randint(8, 40), g.randint(5, 30)
    lo, up, it = [], [], []
    for _ in range(n):
        t = g.randrange(3)
        lo.append(0.0)
        up.append(1.0 if t == 0 else float(g.randint(1, 20)) if t == 1 else 10.0 ** g.randint(1, 5))
        it.append(mip and (t == 0 or g.random() < 0.3))
    x0 = [float(g.randint(0, int(u))) if i else math.floor(g.uniform(0, u) * 8) / 8 for u, i in zip(up, it)]
    c = [round(g.uniform(-3, 7), 2) for _ in range(n)]
    big = g.uniform(0.1, 0.5)
    rows, neq = [], 0
    for _ in range(m):
        k = g.randint(2, min(n, 8))
        r = {j: float(g.choice([-1, 1]) * g.randint(1, 9)) for j in g.sample(range(n), k)}
        if g.random() < big:
            for j in g.sample(sorted(r), g.randint(1, min(3, k))):
                r[j] = float(g.choice([-1, 1])) * (round(10.0 ** g.uniform(3, 7) * 8) / 8 if g.random() < 0.5 else float(round(10.0 ** g.uniform(3, 7))))
        act = sum(v * x0[j] for j, v in r.items())
        s = max(1.0, abs(act)) * g.choice([0.0, 0.0, 1e-3, 0.3])
        t = g.randrange(3)
        # 均衡式は列の 1/3 まで (WIDE_EQ=all で制限なし。列より多いと解が 1 点に決まり、丸めが増えて実行不能と答える別の誤りに当たる)
        if t == 2 and neq >= n // 3 and os.environ.get("WIDE_EQ") != "all":
            t = g.randrange(2)
        neq += t == 2
        rows.append((sorted(r.items()), act if t == 2 else act - s if t == 1 else -inf, act if t == 2 else inf if t == 1 else act + s))
    return lo, up, it, c, rows


def viol(p, x, tol):
    """x が p の境界・行を守っているか (整数列は丸めてから)。守っていれば目的値、破れていれば None"""
    lo, up, it, c, rows = p
    x = [float(round(v)) if i else v for v, i in zip(x, it)]
    if any(v < l - tol or v > u + tol for v, l, u in zip(x, lo, up)):
        return None
    for r, l, u in rows:
        a = sum(v * x[j] for j, v in r)
        t = tol * max(1.0, max(abs(v) for _, v in r))
        if a < l - t or a > u + t:
            return None
    return sum(a * b for a, b in zip(c, x))


def highs(p, strict):
    lo, up, it, c, rows = p
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("threads", 1)
    h.setOptionValue("time_limit", 20.0)
    if strict:
        h.setOptionValue("presolve", "off")
        for o in ("primal_feasibility_tolerance", "dual_feasibility_tolerance", "mip_feasibility_tolerance"):
            h.setOptionValue(o, 1e-9)
    for j, (l, u) in enumerate(zip(lo, up)):
        h.addVar(l, u)
        h.changeColCost(j, c[j])
        if it[j]:
            h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in rows:
        h.addRow(l if l > -inf else -highspy.kHighsInf, u if u < inf else highspy.kHighsInf, len(r), [j for j, _ in r], [v for _, v in r])
    h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
        return None
    return viol(p, list(h.getSolution().col_value), 1e-6)


def ours(p):
    lo, up, it, c, rows = p
    M = Model()
    xs = [M.add_variable(int if i else float, l, u) for l, u, i in zip(lo, up, it)]
    M.set_objective(sum(a * x for a, x in zip(c, xs)))
    for r, l, u in rows:
        e = sum(v * xs[j] for j, v in r)
        if l == u:
            M.add_constraint(e == l)
        elif l > -inf:
            M.add_constraint(e >= l)
        else:
            M.add_constraint(e <= u)
    kw = dict(threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), mip_rel_gap=0.0, time_limit=30.0) if any(it) else dict(lp_solver=os.environ.get("WIDE_SOLVER", "simplex"), **({"threads": int(os.environ["WIDE_THREADS"])} if "WIDE_THREADS" in os.environ else {}))
    s = M.solve(**kw)
    x = [v.value for v in xs] if s.status == "optimal" else None
    return s.status, s.objective, x


if __name__ == "__main__":
    N = int(sys.argv[1])
    st = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    mip = len(sys.argv) > 3 and sys.argv[3] == "mip"
    bad = noref = differ = 0
    for seed in range(st, st + N):
        p = gen(seed, mip)
        refs = [v for v in (highs(p, False), highs(p, True)) if v is not None]
        status, obj, x = ours(p)
        noref += not refs
        if status == "optimal" and any(abs(obj - v) <= 1e-6 * (1 + abs(v)) for v in refs):
            continue
        z = viol(p, x, 1e-6) if x else None
        if status == "optimal" and z is not None and (not refs or z <= min(refs) + 1e-6 * (1 + abs(min(refs)))):
            differ += 1
            continue
        bad += 1
        if bad <= 10:
            print("seed", seed, "ours", status, obj, "checked", z, "highs", refs)
    print(f"bad {bad} of {N} (HiGHS の確かめた点なし {noref}、当方の方が良い {differ})")
