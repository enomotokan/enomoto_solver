"""EQLIT (LCG の中の同値の文字のまとめ) の確かめ: 同値の文字が隠れた 0-1 の問題で、HiGHS と最適値・状態を突き合わせる
(python analysis/eqlit_20261209/fuzz_eqlit.py 問題数 [開始seed])。印 (ENOMOTO_MIP_PRELCG=A・ENOMOTO_MIP_EQLIT=1 など) は外から渡す
(fuzz_eqlit.sh)。

問題の型 (種ごとに混ぜる):
- 同値の組: 0-1 列の組 (x, y) を、補助の列 a を挟んだ含意の輪 x <= a、a <= y、y <= x (や否定の形 x + y = 1 を 2 本の不等式と 3 文字の節で)
  に埋める。前処理のプロービングで見つかるものと、探索で学ぶ長さ 2 の節からしか出ないものが混ざる。
- 3 文字の節 (Σ 文字 >= 1)、ナップサックの行 (Σ w x <= c)、集合詰め込みの行 (Σ x <= 1)。
- 一部の問題では一般整数の列と連続列を足す (同値は 0-1 列だけ。書き直さない文字が混ざる)。
- 目的は乱数の費用 (同点を含む)。一部は実行不能になりうる。
求解の標準エラーから `MIP: EQLIT {...}` (通算) を読み、回した数・見つけた同値の数などを足す。"""
import json, os, random, re, sys, tempfile, time, highspy
from enomoto_solver import Model

inf = float('inf')


def gen(seed):
    g = random.Random(seed)
    nb = g.randint(40, 160)
    lo, up, c, it = [], [], [], []
    for _ in range(nb):
        lo.append(0.0); up.append(1.0); c.append(float(g.randint(-10, 10))); it.append(True)
    rows, rlo, rup = [], [], []

    def lit(j, pos):
        # 文字の和の項: pos なら x、そうでなければ 1 − x (定数は右辺へ)
        return (j, 1.0 if pos else -1.0), (0.0 if pos else 1.0)

    def clause(ls):
        # Σ 文字 >= 1
        r, k = [], 0.0
        for j, pos in ls:
            t, kk = lit(j, pos)
            r.append(t); k += kk
        rows.append(r); rlo.append(1.0 - k); rup.append(inf)

    # 同値の輪
    for _ in range(g.randint(2, max(3, nb // 6))):
        x, y = g.sample(range(nb), 2)
        neg = g.random() < 0.4
        if g.random() < 0.5:
            # 補助の列 a: x -> a -> y' -> x (y' は y か 1 − y)
            a = len(lo); lo.append(0.0); up.append(1.0); c.append(float(g.randint(-3, 3))); it.append(True)
            clause([(x, False), (a, True)])
            clause([(a, False), (y, not neg)])
            clause([(y, neg), (x, True)])
        else:
            # 3 文字の節の組で x -> y' を z で場合分け (x ∧ z -> y'、x ∧ ¬z -> y'): 長さ 2 の節 ¬x ∨ y' は探索で学ぶ
            z = g.randrange(nb)
            if z in (x, y):
                continue
            clause([(x, False), (z, False), (y, not neg)])
            clause([(x, False), (z, True), (y, not neg)])
            w = g.randrange(nb)
            if w not in (x, y):
                clause([(y, neg), (w, False), (x, True)])
                clause([(y, neg), (w, True), (x, True)])
    # 3 文字の節
    for _ in range(g.randint(nb, 4 * nb)):
        vs = g.sample(range(nb), 3)
        clause([(j, g.random() < 0.5) for j in vs])
    # ナップサック
    for _ in range(g.randint(1, 4)):
        vs = g.sample(range(nb), g.randint(3, min(nb, 10)))
        w = [g.randint(1, 20) for _ in vs]
        rows.append([(j, float(a)) for j, a in zip(vs, w)]); rlo.append(-inf); rup.append(float(max(1, int(sum(w) * g.uniform(0.3, 0.8)))))
    # 集合詰め込み
    for _ in range(g.randint(0, 3)):
        vs = g.sample(range(nb), g.randint(2, min(nb, 6)))
        rows.append([(j, 1.0) for j in vs]); rlo.append(-inf); rup.append(1.0)
    # 一般整数・連続列
    if g.random() < 0.3:
        for _ in range(g.randint(1, 3)):
            k = len(lo); integer = g.random() < 0.5
            lo.append(0.0); up.append(float(g.randint(2, 6))); c.append(float(g.randint(-5, 5))); it.append(integer)
            vs = g.sample(range(nb), 2)
            rows.append([(k, 1.0)] + [(j, -float(g.randint(1, 3))) for j in vs]); rlo.append(-inf); rup.append(float(g.randint(0, 2)))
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


KEYS = ("runs", "equiv", "fixed", "contradictions", "clauses_rewritten", "removed_taut", "removed_dup", "removed_subsumed", "eq_rows", "rows_rewritten", "returned_equiv", "returned_fixed", "kept_inside", "no_input", "lines")
TOT = dict((k, 0) for k in KEYS)
WITH = {"runs": 0, "equiv": 0}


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
    sys.stderr.flush()
    fd = os.dup(2)
    with tempfile.TemporaryFile(mode='w+') as f:
        os.dup2(f.fileno(), 2)
        try:
            s = M.solve(mip_rel_gap=1e-9, log=False, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
        finally:
            os.dup2(fd, 2); os.close(fd)
        f.seek(0)
        txt = f.read()
    got = {"runs": 0, "equiv": 0}
    for m in re.findall(r'MIP: EQLIT (\{[^}]*\})', txt):
        d = json.loads(m)
        d["lines"] = 1
        for k in KEYS:
            TOT[k] += d.get(k, 0)
        got["runs"] += d.get("runs", 0); got["equiv"] += d.get("equiv", 0)
    WITH["runs"] += got["runs"] > 0; WITH["equiv"] += got["equiv"] > 0
    return s.status, s.objective, s.nodes


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; t0 = time.time(); stat = {}
for seed in range(start, start + N):
    lp = gen(seed)
    hs, ho = highs(lp); os_, oo, nd = ours(lp)
    hmap = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    stat[hmap] = stat.get(hmap, 0) + 1
    ok = (hmap == os_) and (hmap != 'optimal' or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
    if not ok:
        bad += 1
        if bad <= 10: print("seed", seed, "highs", hs, ho, "ours", os_, oo, flush=True)
print("bad", bad, "of", N, "status", stat, "problems with EQLIT runs", WITH["runs"], "with equivalences", WITH["equiv"], "EQLIT", json.dumps(TOT), "time %.1f" % (time.time() - t0))
