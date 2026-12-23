"""巨大な有限の境界の型の fuzz (2026-12-07、analysis/bigbound_20261207): python scripts/mip_fuzz_bigbound.py 問題数 [開始seed]
種ごとに 2 つの型を作り、上限のない整数列の半分 (乱数で選ぶ) に 9.2e17 の有限の上限を置く (nu25-pr12 で被約費用の固定が作った値):
- gen: scripts/mip_fuzz_vs_highs.py の問題作り。
- rc: analysis/prelcg_20261206/fuzz_rcbig.py (EwwjY) の問題作り (上限のない一般整数列を 0-1 列との等式・不等式でつなぎ、目的に 5 の刻み)。
  直す前の版はこの型で誤答になった (伝播の活動量・衝突の説明の桁落ち)。
数学的には同じ問題なので、上限を無限に戻した問題の HiGHS の最適値と突き合わせる (HiGHS 自身は巨大な有限の境界で誤ることがあるので、
巨大な境界の問題は HiGHS に解かせない)。こちらの解は、巨大な境界つきの問題で実行可能かも確かめる。ENOMOTO_MIP_REL_GAP=1e-9 で回す。
スレッド数は ENOMOTO_MIP_THREADS (なければライブラリの既定) を Model.solve に渡す。"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# 土台の台本は import しただけで自分の fuzz を回すので、問題数 0 にして読み込む
_argv = sys.argv; sys.argv = [_argv[0], "0"]
_out = sys.stdout; sys.stdout = open(os.devnull, "w")
import mip_fuzz_vs_highs as base  # noqa: E402
sys.stdout = _out; sys.argv = _argv
from enomoto_solver import Model  # noqa: E402
BIG = 9.2e17
INF = float("inf")
THREADS = int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None



def gen_rc(seed):
    g = random.Random(seed)
    nb = g.randint(6, 30)   # 0-1 列 (目的は 5 の倍数)
    ng = g.randint(2, 8)    # 上限のない一般整数列 (目的 0 か 5 の倍数)
    n = nb + ng
    lo = [0.0] * n; up = [1.0] * nb + [INF] * ng
    c = [5.0 * g.randint(1, 20) for _ in range(nb)] + [0.0 if g.random() < 0.6 else 5.0 * g.randint(0, 3) for _ in range(ng)]
    it = [True] * n
    x0 = [float(g.random() < 0.5) for _ in range(nb)] + [float(g.randint(0, 6)) for _ in range(ng)]
    rows = []; rlo = []; rup = []
    # 一般整数列ごとに、0-1 列との等式 (一般整数列 = 0-1 列の重みつきの和 + 定数) か、その上下の不等式を作る
    for k in range(ng):
        j = nb + k
        sub = g.sample(range(nb), min(nb, g.randint(2, 6)))
        r = [(i, float(g.randint(1, 3))) for i in sub] + [(j, -1.0)]
        act = sum(v * x0[i] for i, v in r)
        t = g.randrange(3)
        if t == 0: rlo.append(act); rup.append(act)
        elif t == 1: rlo.append(-INF); rup.append(act + g.randint(0, 2))
        else: rlo.append(act - g.randint(0, 2)); rup.append(INF)
        rows.append(r)
    # 0-1 列の被覆・詰め込みの行
    for _ in range(g.randint(2, 10)):
        sub = g.sample(range(nb), min(nb, g.randint(2, 7)))
        r = [(i, 1.0) for i in sub]
        act = sum(x0[i] for i in sub)
        if g.random() < 0.5: rlo.append(max(1.0, act) if act >= 1 else act); rup.append(INF)
        else: rlo.append(-INF); rup.append(max(act, 1.0))
        rows.append(r)
    # 一般整数列の和の下限 (目的 0 の列を動かす)
    rows.append([(nb + k, 1.0) for k in range(ng)]); rlo.append(sum(x0[nb:]) - g.randint(0, 3)); rup.append(INF)
    return lo, up, c, it, rows, rlo, rup


def gen(seed, kind):
    lo, up, c, it, rows, rlo, rup = base.gen(seed) if kind == "gen" else gen_rc(seed)
    g = random.Random(seed * 7919 + 1)
    upb = [BIG if (it[j] and up[j] == INF and g.random() < 0.5) else up[j] for j in range(len(lo))]
    return (lo, up, c, it, rows, rlo, rup), upb


def ours(lp, upb):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], upb[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -INF: M.add_constraint(e >= l)
            if u < INF: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=THREADS, log=False)
    return s.status, s.objective, ([x.value for x in xs] if s.status == "optimal" else None)


def highs_fixed(lp):
    """HiGHS で解き、その解の整数列を丸めて固定した LP を HiGHS で解き直した値 (HiGHS の値が整数の許容 (1e-8 程度のずれ) を使って
    低く出たときの、厳密に整数な点での値。analysis/widecheck_20261222 の 1 節、種 33291)。解けなければ None"""
    import highspy
    lo, up, c, it, rows, rlo, rup = lp
    K = highspy.kHighsInf
    def build(fix):
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
        for j in range(len(lo)):
            l, u = (fix[j], fix[j]) if fix is not None and it[j] else (lo[j], up[j])
            h.addVar(l if l > -INF else -K, u if u < INF else K); h.changeColCost(j, c[j])
            if fix is None and it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
        for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -INF else -K, u if u < INF else K, len(r), [a for a, _ in r], [b for _, b in r])
        h.run(); return h
    h = build(None)
    if h.modelStatusToString(h.getModelStatus()) != "Optimal":
        return None
    x = list(h.getSolution().col_value)
    h2 = build([float(round(v)) for v in x])
    return h2.getInfo().objective_function_value if h2.modelStatusToString(h2.getModelStatus()) == "Optimal" else None


def violation(lp, upb, x):
    lo, up, c, it, rows, rlo, rup = lp
    v = max(max(lo[j] - x[j], x[j] - upb[j]) for j in range(len(lo)))
    for r, l, u in zip(rows, rlo, rup):
        a = sum(cv * x[j] for j, cv in r)
        v = max(v, l - a, a - u)
    vi = max([abs(x[j] - round(x[j])) for j in range(len(lo)) if it[j]] or [0.0])
    return v, vi


if __name__ == "__main__":
    N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    bad = 0; nbig = 0; t0 = time.time()
    for s, kind in ((s, k) for s in range(s0, s0 + N) for k in ("gen", "rc")):
        lp, upb = gen(s, kind)
        nbig += any(v == BIG for v in upb)
        hs, hv = base.highs(lp)
        st, ov, x = ours(lp, upb)
        ok = (hs == "Optimal" and st == "optimal" and abs(hv - ov) <= 1e-6 * max(1, abs(hv))) or (hs == "Infeasible" and st == "infeasible") or (hs not in ("Optimal", "Infeasible") and st not in ("optimal", "infeasible"))
        if ok and x is not None:
            v, vi = violation(lp, upb, x)
            ok = v <= 1e-6 and vi <= 1e-6
        # HiGHS の値と合わないとき: HiGHS の解の整数を丸めて固定した LP の値 hf とも比べる。HiGHS は整数の許容の内のずれで低い値を
        # 出すことがある (種 33291)。こちらの値が [HiGHS の値, hf] (許容つき) に入り、解が実行可能なら正しいと見る
        if not ok and hs == "Optimal" and st == "optimal" and x is not None:
            hf = highs_fixed(lp)
            tol = 1e-6 * max(1, abs(hv))
            v, vi = violation(lp, upb, x)
            if hf is not None and hv - tol <= ov <= max(hv, hf) + tol and v <= 1e-6 and vi <= 1e-6:
                ok = True
                print("seed", s, kind, "highs", hv, "highs with its integers rounded and fixed", hf, "ours", ov, "-> ok (HiGHS used the integrality tolerance)", flush=True)
        if not ok:
            bad += 1
            print("seed", s, kind, "highs (bounds infinite)", hs, hv, "ours (bounds 9.2e17)", st, ov, flush=True)
    print("bad", bad, "of", 2 * N, "(problems with a 9.2e17 bound", nbig, ") time", round(time.time() - t0, 1))
