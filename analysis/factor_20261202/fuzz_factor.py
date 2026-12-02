"""共通部分のくくり出し (`ENOMOTO_MIP_FACTOR`) の正しさの確かめ: 階数 1 の塊 (行 3〜6 本 × 列 3〜6 本、`a_ij = c_i b_j`) を 1〜2 個埋めた
乱数の小さな MIP を作り、HiGHS と最適値を突き合わせる (scripts/mip_fuzz_vs_highs.py の作り方に塊を足したもの)。
使い方 (リポジトリの根から): ENOMOTO_MIP_FACTOR=1v ENOMOTO_MIP_REL_GAP=1e-9 python analysis/factor_20261202/fuzz_factor.py 問題数 [開始 seed] [スレッド数]
`v` で出る `MIP: FACTOR:` の行を数え、くくり出しが実際に起きた問題の数も出す。"""
import os, random, sys, tempfile, time
import types
# scripts/mip_fuzz_vs_highs.py の作り方 (gen・highs・Model) だけを使う (台本の本体の回しは読み込まない)
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts/mip_fuzz_vs_highs.py")).read()
base = types.SimpleNamespace()
_ns = {}
exec(_src.split("\nN=int(")[0], _ns)
base.gen, base.highs, base.Model = _ns["gen"], _ns["highs"], _ns["Model"]


def gen(seed):
    g = random.Random(seed)
    lo, up, c, it, rows, rlo, rup = base.gen(seed)
    n = len(lo)
    rows = [dict(r) for r in rows]
    x0 = []
    for j in range(n):
        v = (lo[j] + (up[j] - lo[j]) * g.random()) if up[j] < float("inf") else lo[j] + 3 * g.random()
        if it[j]:
            v = min(max(round(v), lo[j]), up[j])
        x0.append(v)
    for _ in range(1 + g.randrange(2)):
        nr, nc = 3 + g.randrange(4), 3 + g.randrange(4)
        cols = g.sample(range(n), min(nc, n))
        b = [float(g.choice([1, 2, 3, -1, -2, 0.5])) for _ in cols]
        for _ in range(nr):
            ci = float(g.choice([1, 2, -1, 3, -0.5]))
            r = {j: ci * bj for j, bj in zip(cols, b)}
            for _ in range(g.randrange(3)):
                j = g.randrange(n)
                if j not in r:
                    r[j] = float(round((g.random() - 0.5) * 20)) or 1.0
            act = sum(v * x0[j] for j, v in r.items())
            t = g.randrange(4)
            if t == 0:
                rlo.append(-float("inf")); rup.append(act + g.random() * 3)
            elif t == 1:
                rlo.append(act - g.random() * 3); rup.append(float("inf"))
            elif t == 2:
                rlo.append(act - g.random() * 2); rup.append(act + g.random() * 2)
            else:
                rlo.append(act); rup.append(act)
            rows.append(r)
    return lo, up, c, it, [list(r.items()) for r in rows], rlo, rup


def ours_capture(lp, threads):
    """stderr (fd 2) を一時ファイルに向けて解き、`MIP: FACTOR:` の行があったかも返す"""
    f = tempfile.TemporaryFile(mode="w+b")
    old = os.dup(2)
    os.dup2(f.fileno(), 2)
    try:
        lo, up, c, it, rows, rlo, rup = lp
        M = base.Model()
        xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
        M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
        for r, l, u in zip(rows, rlo, rup):
            e = sum(v * xs[j] for j, v in r)
            if l == u:
                M.add_constraint(e == l)
            else:
                if l > -float("inf"):
                    M.add_constraint(e >= l)
                if u < float("inf"):
                    M.add_constraint(e <= u)
        s = M.solve(mip_rel_gap=1e-9, threads=threads)
        x = [v.value for v in xs] if s.status == "optimal" else None
    finally:
        os.dup2(old, 2)
        os.close(old)
    f.seek(0)
    hit = b"MIP: FACTOR:" in f.read() and True
    return s.status, s.objective, hit, x


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp
    if any(x[j] < lo[j] - tol or x[j] > up[j] + tol or (it[j] and abs(x[j] - round(x[j])) > tol) for j in range(len(x))):
        return False
    return all(l - tol * (1 + abs(l)) <= sum(v * x[j] for j, v in r) <= u + tol * (1 + abs(u)) for r, l, u in zip(rows, rlo, rup))


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0; th = int(sys.argv[3]) if len(sys.argv) > 3 else 1
bad = hits = hwrong = 0; t0 = time.time()
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = base.highs(lp)
    os_, oo, hit, x = ours_capture(lp, th)
    hits += hit
    hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(hs, hs)
    ok = (hmap == os_) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok and x is not None and feasible(lp, x) and (hmap != "optimal" or oo < ho):
        # 当方の解が元の問題で実行可能で、HiGHS の答 (実行不能・より悪い最適値) より良い: HiGHS 側の誤りとして別に数える
        hwrong += 1
        print("seed", seed, "highs", hs, ho, "ours (feasible, better)", os_, oo, "factored", hit, flush=True)
    elif not ok:
        bad += 1
        if bad <= 10:
            print("seed", seed, "highs", hs, ho, "ours", os_, oo, "factored", hit, flush=True)
print("bad", bad, "of", N, "factored", hits, "highs_wrong", hwrong, "time %.1f" % (time.time() - t0))
