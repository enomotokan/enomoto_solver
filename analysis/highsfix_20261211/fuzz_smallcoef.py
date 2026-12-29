"""HIGHSFIX の fuzz (HiGHS #3507・#3468 の形): 定義域の大きい連続列に小さい係数、ほかの列に大きい係数を混ぜた小さい MIP で、
HiGHS と最適値を突き合わせる。python fuzz_smallcoef.py 問題数 [開始の種 [秒の上限]]
秒の上限を渡すと、作った点で判定する厳しい形 (`strict`) で回す。
- 整数列 3〜8 本 (0-1 か 0..10)、連続列 2〜5 本 (上限 1e3・1e6・1e9 のどれか)。行 3〜8 本 (≤・≥・等式)。
- 係数は「ふつう (±1〜±5)」「大きい (±1e3〜±1e6、大 M)」「小さい (±1e-9〜±1e-5)」を混ぜる。小さい係数は連続列に多く置く。
- 行の右辺は乱数の整数点 (連続列は 0 か上限の何割か) での活動量から作るので、実行可能な点が必ず 1 つある。
  ただし活動量は倍精度なので、丸め 1 つで厳密には実行不能な問題がある (analysis/widecoef_20261224/exact032)。
- 比べ先は highspy (PYTHONPATH で 1.16.1 を前に置いて回す)。最初に HIGHSPY: <版> を標準エラーに出す。比べ先は子プロセスで解き、落ちたら比べない。
- 食い違い (状態か最適値) と、当方の解が元の行・境界・整数性を満たさないものを BAD。当方の方が良い値で当方の解が実行可能なら REFBAD (比べ先の誤り)。
- スレッド数は ENOMOTO_MIP_THREADS を Model.solve に渡す。ENOMOTO_MIP_REL_GAP=1e-9 で回す。"""
import importlib.metadata, os, random, sys, time
import highspy
from enomoto_solver import Model
print("HIGHSPY:", importlib.metadata.version("highspy"), file=sys.stderr)
inf = float("inf")
THREADS = int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None


def gen(seed, with_x0=False):
    g = random.Random(seed)
    ni, nc, m = g.randint(3, 8), g.randint(2, 5), g.randint(3, 8)
    lo, up, it = [], [], []
    for _ in range(ni):
        lo.append(0.0); up.append(1.0 if g.random() < 0.6 else 10.0); it.append(True)
    for _ in range(nc):
        lo.append(0.0); up.append(g.choice([1e3, 1e6, 1e9])); it.append(False)
    n = ni + nc
    x0 = [float(g.randint(int(lo[j]), int(up[j]))) if it[j] else up[j] * g.choice([0.0, 0.0, 0.1, 0.5, 1.0]) for j in range(n)]
    rows, rlo, rup = [], [], []
    for _ in range(m):
        cols = g.sample(range(n), g.randint(2, min(n, 5)))
        r = []
        for j in cols:
            k = g.random()
            if not it[j] and k < 0.5:
                a = g.choice([-1, 1]) * 10 ** g.uniform(-9, -5)
            elif k < 0.75:
                a = g.choice([-1, 1]) * float(g.randint(1, 5))
            else:
                a = g.choice([-1, 1]) * round(10 ** g.uniform(3, 6))
            r.append((j, a))
        act = sum(a * x0[j] for j, a in r)
        t = g.randrange(4)
        slack = g.choice([0.0, 0.0, 0.5, 1.0, 1e-6, 1e-3])
        if t <= 1:
            rlo.append(-inf); rup.append(act + slack)
        elif t == 2:
            rlo.append(act - slack); rup.append(inf)
        else:
            rlo.append(act); rup.append(act)
        rows.append(r)
    cost = [float(g.randint(-5, 5)) if it[j] else g.choice([0.0, 0.0, 1e-6, -1e-6, 1e-3]) for j in range(n)]
    if with_x0:
        return (lo, up, cost, it, rows, rlo, rup), x0
    return lo, up, cost, it, rows, rlo, rup


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp
    for j, v in enumerate(x):
        if v < lo[j] - tol * (1 + abs(lo[j])) or v > up[j] + tol * (1 + abs(up[j])) or (it[j] and abs(v - round(v)) > tol):
            return False
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if a < l - tol * (1 + abs(l)) or a > u + tol * (1 + abs(u)):
            return False
    return True


def highs(lp, with_x=False):
    """比べ先を子プロセスで解く (HiGHS 1.16.1 は種 374 で落ちる。落ちたら状態 "HiGHS crash" を返し、比べない)"""
    import multiprocessing as mp
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    pr = ctx.Process(target=lambda: q.put(_highs(lp, with_x)))
    pr.start(); pr.join()
    if pr.exitcode != 0:
        return ("HiGHS crash", None, None) if with_x else ("HiGHS crash", None)
    return q.get()


def _highs(lp, with_x=False):
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]:
            h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    st, v = h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value
    return (st, v, list(h.getSolution().col_value)) if with_x else (st, v)


def ours(lp, tl=None):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u:
            M.add_constraint(e == l)
        else:
            if l > -inf:
                M.add_constraint(e >= l)
            if u < inf:
                M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=1e-9, threads=THREADS, **({"time_limit": tl} if tl else {}))
    return s.status, s.objective, [x.value for x in xs] if s.status == "optimal" else None


# 調べ終わった種 (2026-12-25 に直した。analysis/widecoef_20261224 の 25 節、有理数だけの smallcoef_exact.py)。BAD・UNSOLVED の行に書き添えるだけで、数えは変えない。
# 「厳密」は行を少しも緩めないとき。本当の誤りは「本当の誤答」と書いた種だけ (33 節)
KNOWN = {
    28: "当方の -2 が厳密な最適 (証明つき)。-3 は行を丸め 1 つ分緩めたとき",
    193: "4T だけの揺れ (40 回に 5〜9 回、正しい値のまま結論なし)。厳密な最適は -118.00049",
    199: "結論なし。厳密な最適は 31.041634 (証明つき)。丸めの分だけ破る点を最適と返さない",
    1488: "厳密には実行不能 (証明つき)。4T は走りによって結論なし",
    177: "結論なし。厳密な最適は -47.263 (証明つき)。行を許容 1e-6 相対まで緩めると -147 まで下がる",
    643: "結論なし。厳密な最適は 4.0 (証明つき)。3.999 は行を丸めの分だけ破る点",
    633: "当方の 501 が厳密な最適 (整数の組を総当たり)。497 は 2.3e11 級の行を丸め 1 つ分 (8.6e-6) 破る",
    744: "当方が厳密に正しい (7.0001。HiGHS の点は許容の分だけ低い)",
    1045: "当方の 16 が厳密な最適 (総当たり)。12 は行を丸め 1 つ分緩めたとき",
    887: "当方の 499881.62 が厳密な最適 (総当たり)。右辺 1.5e14 の等式行の丸め 1 つで 75 動く",
    1230: "当方の 0.000499978 が厳密な最適 (証明つき)",
    54: "厳密には実行不能 (総当たり)。丸めの緩め方で最適が変わる (ulp の 1/4 倍で -0.0379、1/2 倍で -0.1007)。当方の点は前の -0.11278 より行の破れが小さい",
    118: "厳密には実行不能 (総当たり)。許容で最適が変わる (7・0・-6)",
    224: "厳密には実行不能 (総当たり)。丸め 1 つ分緩めると当方の値。返した点が判定の許容に掛かる",
    857: "厳密には実行不能 (総当たり)。許容で最適が変わる (520.8・25)",
    1672: "厳密には実行不能 (総当たり)。丸め 1 つ分緩めると当方の値",
    787: "厳密な最適は -20.51081 (証明つき)。1T は結論なし (値 -20.51037)、4T は -20.51091 を最適と返す",
    835: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    2025: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    2182: "結論なし。厳密な最適は 6.099999 (証明つき)",
    2478: "当方の -1032.5 が厳密な最適 (証明つき)",
    2707: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    2734: "本当の誤答 (1T)。厳密な最適は -15.9 (証明つき)。係数 1.3e-6 の連続列の境界の丸めで、伝播が最適解の枝を閉じる",
    2796: "当方の 0.999 が厳密な最適 (証明つき)",
    3112: "厳密な最適は 0.5999938 (証明つき)。当方は 1.7e-6 だけ悪い",
    3521: "当方の -24 が厳密な最適 (証明つき)",
    3809: "当方の 100090.5924 が厳密な最適 (証明つき)",
    3847: "当方の 26.5000991 が厳密な最適 (証明つき)",
    3864: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    4124: "当方の -60 が厳密な最適 (証明つき)",
    4206: "当方の 23.9985 が厳密な最適 (証明つき)",
    4341: "当方の 9.0005 が厳密な最適 (証明つき)",
    4476: "厳密には実行不能 (証明つき)。丸め 1 つ分緩めた最適は -988、当方は -984",
    4631: "当方の 32.1 が厳密な最適 (証明つき)",
    5297: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    5456: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    5520: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    5588: "当方の 500010.001 が厳密な最適 (証明つき)",
    5692: "当方の -1012.9 が厳密な最適 (証明つき)",
    5734: "当方の値は丸め 1 つ分緩めた最適。厳密には実行不能 (証明つき)",
    5745: "当方の -6.9995 が厳密な最適 (証明つき)",
}


def note(s):
    return ["| 調べ済み: " + KNOWN[s]] if s in KNOWN else []


def strict(N, s0, tl):
    """作った点 x0 と「行を満たす HiGHS の解」で判定する (比べ先の「実行不能」は使わない。どの問題も x0 で実行可能)。時間切れ・結論なしも失敗。
    BAD: 「実行不能」・行を満たさない解・知られた点より悪い「最適」。UNSOLVED: 最適と言えずに終わった (時間切れ・結論なしなど)"""
    bad = uns = 0; t0 = time.time()
    for s in range(s0, s0 + N):
        lp, x0 = gen(s, True)
        obj = lambda x: sum(a * b for a, b in zip(lp[2], x))
        _, _, hx = highs(lp, True)
        hx = hx and [round(v) if i else v for v, i in zip(hx, lp[3])]
        best = min([obj(x) for x in (x0, hx) if x and feasible(lp, x, 1e-9)] or [obj(x0)])
        st, v, x = ours(lp, tl)
        if st == "infeasible" or (st == "optimal" and (not feasible(lp, x) or v > best + 1e-6 * (1 + abs(best)))):
            bad += 1; print("BAD", s, st, v, "best", best, "" if x is None else feasible(lp, x), *note(s), flush=True)
        elif st != "optimal":
            uns += 1; print("UNSOLVED", s, st, v, "best", best, *note(s), flush=True)
    print(f"bad {bad} unsolved {uns} of {N} time {time.time() - t0:.1f}")


if len(sys.argv) > 3:  # python fuzz_smallcoef.py 問題数 開始の種 秒の上限
    strict(int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])); sys.exit()
N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = refbad = 0; st = {}; t0 = time.time()
for s in range(s0, s0 + N):
    lp = gen(s)
    hs, hv = highs(lp)
    os_, ov, x = ours(lp)
    st[hs] = st.get(hs, 0) + 1
    ok = True
    if hs == "Optimal":
        ok = os_ == "optimal" and abs(ov - hv) <= 1e-6 * (1 + abs(hv)) and feasible(lp, x)
    elif hs == "Infeasible":
        ok = os_ == "infeasible"
    if not ok and hs == "Optimal" and os_ == "optimal" and ov < hv - 1e-6 * (1 + abs(hv)) and feasible(lp, x):
        refbad += 1; print("REFBAD", s, hs, hv, os_, ov, flush=True)
    elif not ok:
        bad += 1; print("BAD", s, hs, hv, os_, ov, "feasible" if x is not None and feasible(lp, x) else "", flush=True)
print(f"bad {bad} of {N} statuses {st} time {time.time() - t0:.1f}" + (f" refbad {refbad}" if refbad else ""))
