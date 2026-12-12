"""CLRSYM の正しさの fuzz: 色の入れ替えの対称性をもつ乱数の問題で、HiGHS と最適値を突き合わせる。
python analysis/clrsym_20261212/fuzz_color.py 問題数 [開始の種]  (環境変数 ENOMOTO_MIP_CLRSYM・ENOMOTO_MIP_THREADS はそのまま渡る)

形 (種ごとに選ぶ):
- 頂点彩色: x_{v,k} (Σ_k x_{v,k} = 1)、辺 uv と色 k ごとに x_{u,k} + x_{v,k} ≤ w_k、目的 Σ_k w_k (+ 一部で頂点ごとの費用を色によらず足す)。
- 辺彩色: x_{e,k} (Σ_k x = 1)、頂点と色ごとに Σ_{e∋v} x_{e,k} ≤ w_k、目的 Σ_k w_k。
- 同じ箱への詰め込み: x_{i,k} (Σ_k x = 1)、箱ごとに Σ_i a_i x_{i,k} ≤ C w_k、目的 Σ_k w_k。一部で仕事の衝突 x_{i,k} + x_{j,k} ≤ 1 を全部の箱に。
- 崩した形 (対称性がないので CLRSYM が働いてはいけない): 上のどれかで、1 色だけ費用を変えるか、1 列の上限を 0 にする。
"""
import random, sys, time, highspy
from enomoto_solver import Model

inf = float("inf")


def gen(seed):
    g = random.Random(seed)
    kind = g.choice(["vertex", "edge", "bin"])
    K = g.randint(3, 5)
    rows = []  # (list of (col, coef), lo, up)
    ncol = 0
    lo, up, cost, it = [], [], [], []

    def col(l, u, c, integ):
        nonlocal ncol
        lo.append(l); up.append(u); cost.append(c); it.append(integ); ncol += 1
        return ncol - 1

    if kind == "vertex":
        nv = g.randint(4, 9)
        edges = [(u, v) for u in range(nv) for v in range(u + 1, nv) if g.random() < 0.45]
        vc = [g.randint(0, 2) if g.random() < 0.3 else 0 for _ in range(nv)]
        x = [[col(0, 1, vc[v], True) for k in range(K)] for v in range(nv)]
        w = [col(0, 1, 1.0, True) for k in range(K)]
        for v in range(nv):
            rows.append(([(x[v][k], 1.0) for k in range(K)], 1.0, 1.0))
        for (u, v) in edges:
            for k in range(K):
                rows.append(([(x[u][k], 1.0), (x[v][k], 1.0), (w[k], -1.0)], -inf, 0.0))
        items = x
    elif kind == "edge":
        nv = g.randint(4, 8)
        edges = [(u, v) for u in range(nv) for v in range(u + 1, nv) if g.random() < 0.5]
        if not edges:
            edges = [(0, 1)]
        x = [[col(0, 1, 0.0, True) for k in range(K)] for _ in edges]
        w = [col(0, 1, 1.0, True) for k in range(K)]
        for e in range(len(edges)):
            rows.append(([(x[e][k], 1.0) for k in range(K)], 1.0, 1.0))
        for v in range(nv):
            inc = [e for e, (a, b) in enumerate(edges) if v in (a, b)]
            if len(inc) < 2:
                continue
            for k in range(K):
                rows.append(([(x[e][k], 1.0) for e in inc] + [(w[k], -1.0)], -inf, 0.0))
        items = x
    else:
        ni = g.randint(3, 9)
        a = [g.randint(1, 9) for _ in range(ni)]
        C = g.randint(max(a), max(a) + 10)
        x = [[col(0, 1, 0.0, True) for k in range(K)] for _ in range(ni)]
        w = [col(0, 1, 1.0, True) for k in range(K)]
        for i in range(ni):
            rows.append(([(x[i][k], 1.0) for k in range(K)], 1.0, 1.0))
        for k in range(K):
            rows.append(([(x[i][k], float(a[i])) for i in range(ni)] + [(w[k], -float(C))], -inf, 0.0))
        if g.random() < 0.5:
            for i in range(ni):
                for j in range(i + 1, ni):
                    if g.random() < 0.25:
                        for k in range(K):
                            rows.append(([(x[i][k], 1.0), (x[j][k], 1.0)], -inf, 1.0))
        items = x
    broken = g.random() < 0.25
    if broken:
        if g.random() < 0.5:
            cost[w[g.randrange(K)]] += 0.5
        else:
            up[items[g.randrange(len(items))][g.randrange(K)]] = 0
    return kind, broken, ncol, lo, up, cost, it, rows


def solve_ours(ncol, lo, up, cost, it, rows):
    import os
    M = Model()
    xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(ncol)]
    M.set_objective(sum(c * x for c, x in zip(cost, xs) if c != 0.0) if any(c != 0.0 for c in cost) else 0 * xs[0])
    for r, l, u in rows:
        e = sum(a * xs[j] for j, a in r)
        if l == u:
            M.add_constraint(e == l)
        else:
            if l > -inf:
                M.add_constraint(e >= l)
            if u < inf:
                M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None, time_limit=60)
    return s.status, s.objective


def solve_highs(ncol, lo, up, cost, it, rows):
    h = highspy.Highs()
    h.silent()
    for j in range(ncol):
        h.addVar(lo[j], up[j])
        h.changeColCost(j, cost[j])
        if it[j]:
            h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in rows:
        h.addRow(l, u, len(r), [j for j, _ in r], [a for _, a in r])
    h.setOptionValue("mip_rel_gap", 0.0)
    h.run()
    st = h.getModelStatus()
    if st == highspy.HighsModelStatus.kInfeasible:
        return "infeasible", None
    return "optimal", h.getInfo().objective_function_value


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0
    t0 = time.time()
    kinds = {}
    for s in range(s0, s0 + n):
        kind, broken, ncol, lo, up, cost, it, rows = gen(s)
        kinds[(kind, broken)] = kinds.get((kind, broken), 0) + 1
        st, obj = solve_ours(ncol, lo, up, cost, it, rows)
        hs, hobj = solve_highs(ncol, lo, up, cost, it, rows)
        ok = (hs == "infeasible" and "infeas" in str(st).lower()) or (hs == "optimal" and obj is not None and abs(obj - hobj) <= 1e-6 * max(1.0, abs(hobj)))
        if not ok:
            bad += 1
            print(f"MISMATCH seed {s} kind {kind} broken {broken}: ours {st} {obj} highs {hs} {hobj}", flush=True)
    print(f"done {n} problems (seeds {s0}..{s0 + n - 1}), mismatches {bad}, kinds {sorted(kinds.items())}, {time.time() - t0:.1f}s", flush=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
