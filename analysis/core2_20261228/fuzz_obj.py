"""core2 の fuzz: 目的の項の多い小さな問題で、示した下界が最適値を越えないこと・「最適」が正しいことを確かめる。
python fuzz_obj.py 問題数 種の始め [秒の上限 5 [くり返し 1]]   (スレッド数は ENOMOTO_MIP_THREADS、役は ENOMOTO_MIP_CORE2 で選ぶ)
- 形: 集合被覆・詰め込みつき被覆・一般整数の被覆・割り当てつきの選び (x ≤ y)。重みは 1 種・数種・ばらばら・小数。負の費用の項も混ぜる。
  3 割ほどに連続列の鎖 (整数とみなす手 `implied_ints` の的と、みなせない形) を足す。
- 目的の持ち方: そのまま / 1 本の列 z に等式 / 下から押さえる不等式 / 符号を裏返した列 / 連続の z / 2 段 (z = z1 + z2)。
- 比べ先は highspy (子プロセス、mip_rel_gap 1e-9、最適と言えたときだけ比べる)。
- 上限を短く (0.05〜0.3 秒) すると、途中の下界 (時間切れの下界) を確かめる。
BAD: 「最適」の値が違う・解が行を満たさない・「実行不能」・下界が最適値を越える。
混んだ台で出る誤りを拾うため、4T は 4 本同時・くり返しでも回す (analysis/dwagg_20261225/rep_smallcoef.py の形)。"""
import collections, json, os, random, sys, time
from pathlib import Path
sys.stdout.reconfigure(line_buffering=True)
src = (Path(__file__).resolve().parents[1] / "highsfix_20261211/fuzz_smallcoef.py").read_text()
exec(src[:src.index("\n# 調べ終わった種")])


def gen(seed):  # noqa: F811
    g = random.Random(seed); kind = g.randrange(4); form = g.randrange(6)
    n, m = g.randint(12, 60), g.randint(10, 60)
    lo, up, it = [0.0] * n, [1.0] * n, [True] * n
    if kind == 2:
        up = [float(g.choice([1, 2, 5, 9])) for _ in range(n)]
    wk = g.randrange(4)
    w = lambda: 1.0 if wk == 0 else float(g.choice([1, 3, 10])) if wk == 1 else float(g.randint(1, 100)) if wk == 2 else round(g.uniform(0.1, 9), 3)
    c = [w() for _ in range(n)]
    if g.random() < 0.3:
        c = [-v if g.random() < 0.15 else v for v in c]
    if g.random() < 0.3:
        c = [0.0 if g.random() < 0.4 else v for v in c]
    rows, rlo, rup = [], [], []
    for _ in range(m):
        S = g.sample(range(n), g.randint(2, min(n, 7)))
        r = [(j, float(g.randint(1, 4)) if kind == 2 else 1.0) for j in S]
        if kind == 1 and g.random() < 0.4:
            rows.append(r); rlo.append(-inf); rup.append(float(g.randint(1, max(1, len(r) - 1))))
        else:
            rows.append(r); rlo.append(float(g.randint(1, 6)) if kind == 2 else float(g.choice([1, 1, 2]) if len(r) > 3 else 1)); rup.append(inf)
    if kind == 3:  # 使う列 (y) を足す: x ≤ y
        for j in range(n // 2):
            lo.append(0.0); up.append(1.0); it.append(True); c.append(w() * 3)
            rows.append([(j, 1.0), (len(lo) - 1, -1.0)]); rlo.append(-inf); rup.append(0.0)
    if g.random() < 0.35:  # 連続列の鎖 (y2 ≤ y1 + x、y1 ≤ x など) に負の費用を置く: 整数とみなせる形とみなせない形 (係数 2・費用の符号違い・逆向き) を混ぜる
        q = []; bad = g.random() < 0.3
        for _ in range(g.randint(2, 12)):
            u = float(g.randint(1, 3)); lo.append(0.0); up.append(u); it.append(False)
            c.append(w() if bad and g.random() < 0.3 else -w())
            for _ in range(g.randint(1, 3)):
                r = [(len(lo) - 1, 2.0 if bad and g.random() < 0.2 else 1.0)] + [(j, -float(g.choice([1, 1, 2]))) for j in g.sample(range(n), g.randint(1, 3))]
                if q and g.random() < 0.6: r.append((g.choice(q), 1.0 if bad and g.random() < 0.3 else -1.0))
                rows.append(r); rlo.append(-inf); rup.append(float(g.randint(0, 1)))
            q.append(len(lo) - 1)
    if form:
        T = [(j, v) for j, v in enumerate(c) if v]
        isint = all(v == int(v) for _, v in T); big = 1.0 + 10 * sum(abs(v) for _, v in T)
        def pack(T, s, eq, integer):
            z = len(lo); lo.append(-big); up.append(big); it.append(integer); c.append(0.0)
            rows.append([(j, -s * v) for j, v in T] + [(z, 1.0)])
            rlo.append(0.0 if eq or s > 0 else -inf); rup.append(0.0 if eq or s < 0 else inf)
            return z
        s = -1.0 if form == 3 else 1.0
        if form == 5 and len(T) > 3:
            h = len(T) // 2; T = [(pack(T[:h], 1.0, True, isint), 1.0), (pack(T[h:], 1.0, g.random() < 0.5, isint), 1.0)]
        z = pack(T, s, form in (1, 5) or form == 4 and g.random() < 0.5, isint and form != 4)
        for j in range(len(c)):
            c[j] = 0.0
        c[z] = s
    return lo, up, c, it, rows, rlo, rup


def ours(lp, tl):  # noqa: F811
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs) if cc))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u:
            M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=THREADS, time_limit=tl)
    return s.status, s.objective, [x.value for x in xs] if s.objective is not None and s.status == "optimal" else None, s.best_bound


if __name__ == "__main__":
    N, s0 = int(sys.argv[1]), int(sys.argv[2]); tl = float(sys.argv[3]) if len(sys.argv) > 3 else 5.0; R = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    J = [(s, lp, *highs(lp)) for s in range(s0, s0 + N) for lp in [gen(s)]]
    t0 = time.time(); st = collections.Counter(); bad = 0
    for s, lp, hs, hv in J:
        for _ in range(R):
            os_, v, x, b = ours(lp, tl); why = []
            if hs == "Optimal":
                tol = 1e-6 * (1 + abs(hv))
                if os_ == "infeasible": why.append("infeasible")
                if os_ == "optimal" and abs(v - hv) > tol: why.append("value")
                if x is not None and not feasible(lp, x): why.append("row")
                if b is not None and b > hv + tol: why.append("bound")
            elif hs == "Infeasible" and os_ == "optimal": why.append("not infeasible")
            st[(hs, os_)] += 1
            if why:
                bad += 1; print("\nBAD", s, why, hs, hv, os_, v, b)
    print(f"\nbad {bad} of {N}x{R} {dict(st)} time {time.time() - t0:.1f}")
