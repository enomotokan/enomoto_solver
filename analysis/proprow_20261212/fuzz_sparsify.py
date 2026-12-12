"""PROPROW s (プロービングの前の疎化の 2 分け) を狙った乱数の MIP で HiGHS と最適値を突き合わせる: python fuzz_sparsify.py 問題数 [開始の種]
(HEAD5 の 2026-12-12 の依頼: 「行を書き換える所に効くもの多め」)。等式を数本作り、ほかの行を「等式の倍 (整数・分数・負) + 数列のずれ」で作る
(疎化で非零が減る (a) と、連続列だけが消える (b) の両方が出るように、等式の列の一部を連続列にする)。係数のごく小さい列 (1e-7〜1e-10) や
無限の境界も混ぜる (小さい係数を消すときの安全側の幅と、境界が無限の列の扱いを通す)。行は ≤・≥・等式・範囲を混ぜ、元の点 x0 で満たすように右辺を置く。
食い違い (状態か最適値) と、当方の解が元の行・境界・整数性を満たさないものを bad と数える (analysis/pregd_20261128/fuzz_domcol.py と同じ判定)。
既定の HiGHS と食い違ったものは、HiGHS (許容 1e-9) と SCIP で判定し直す ([`judge`]、2026-12-12 から)。参照と一致したものは TOLONLY と出し bad に数えない。"""
import random, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
_argv = sys.argv; sys.argv = [_argv[0], "0"]  # 取り込むと台本の本体が走るので、問題数 0 で取り込む
from mip_fuzz_vs_highs import highs, ours  # noqa: E402
sys.argv = _argv
inf = float("inf")
# FS_NOTINY=1: 等式の倍に 1e-7〜1e-10 のずれを足さない (ほとんど平行な行の数値の誤りと、疎化の誤りを分けるため)
import os
NOTINY = os.environ.get("FS_NOTINY") == "1"


def gen(seed):
    g = random.Random(seed)
    n = g.randint(4, 12)
    it, lo, up = [], [], []
    for _ in range(n):
        t = g.randrange(4)
        if t == 0:
            it.append(True); lo.append(0.0); up.append(1.0)
        elif t == 1:
            l = float(g.randrange(-3, 2)); it.append(True); lo.append(l); up.append(l + g.randint(1, 5))
        elif t == 2:
            l = float(g.randrange(-3, 2)); it.append(False); lo.append(l); up.append(l + g.random() * 6 + 0.5)
        else:  # 片側か両側が無限の連続列
            it.append(False)
            lo.append(-inf if g.random() < 0.5 else float(g.randrange(-3, 1)))
            up.append(inf if (lo[-1] > -inf or g.random() < 0.5) else float(g.randrange(1, 4)))
    cost = [float(g.randint(-5, 5)) for _ in range(n)]
    # 無限の境界の列は目的で有界にする向きの費用 (下に有界でない問題を減らす)
    for j in range(n):
        if lo[j] == -inf and up[j] < inf: cost[j] = -abs(cost[j]) - 1.0
        elif up[j] == inf and lo[j] > -inf: cost[j] = abs(cost[j]) + 1.0
        elif lo[j] == -inf and up[j] == inf: cost[j] = 0.0
    def pick(j):
        l = lo[j] if lo[j] > -inf else (up[j] - 3 if up[j] < inf else -2.0)
        u = up[j] if up[j] < inf else l + 3
        v = l + (u - l) * g.random()
        return float(round(v)) if it[j] else v
    x0 = [min(max(pick(j), lo[j]), up[j]) for j in range(n)]
    coef = lambda: float(g.choice([-3, -2, -1, 1, 1, 1, 2, 3, 0.5, -1.5]))
    rows, rlo, rup = [], [], []
    def add(r, kind):
        r = [(j, a) for j, a in r if a != 0.0]
        if not r: return
        act = sum(a * x0[j] for j, a in r)
        if kind == "eq": rlo.append(act); rup.append(act)
        elif kind == "le": rlo.append(-inf); rup.append(act + g.choice([0, 0, 1, 2.5]))
        elif kind == "ge": rlo.append(act - g.choice([0, 0, 1, 2.5])); rup.append(inf)
        else: rlo.append(act - 1); rup.append(act + 1)
        rows.append(r)
    eqs = []
    for _ in range(g.randint(1, 3)):
        cols = g.sample(range(n), g.randint(2, min(n, 5)))
        e = {j: coef() for j in cols}
        eqs.append(e); add(list(e.items()), "eq")
    for _ in range(g.randint(2, 8)):
        e = g.choice(eqs)
        s = g.choice([1.0, -1.0, 2.0, -2.0, 0.5, 3.0, 1.0 / 3.0])
        r = {j: s * a for j, a in e.items()}
        # ずれ: 等式の列を落とす (非零が減らない組み合わせ)、ほかの列を足す、係数を少し変える
        for j in list(r):
            u = g.random()
            if u < 0.15: del r[j]
            elif u < 0.3: r[j] += g.choice([-1.0, 1.0])
            elif u < 0.36 and not NOTINY: r[j] += g.choice([1e-7, -1e-8, 1e-10])  # 打ち消したときに小さい係数が残る
        for j in g.sample(range(n), g.randint(0, 2)):
            r[j] = r.get(j, 0.0) + coef()
        add(list(r.items()), g.choice(["le", "ge", "eq", "rng"]))
    for _ in range(g.randint(0, 2)):
        add([(j, coef()) for j in g.sample(range(n), g.randint(1, min(n, 4)))], g.choice(["le", "ge", "rng"]))
    return lo, up, cost, it, rows, rlo, rup


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp
    for j, v in enumerate(x):
        if v < lo[j] - tol or v > up[j] + tol or (it[j] and abs(v - round(v)) > tol): return False
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if a < l - tol * (1 + abs(l)) or a > u + tol * (1 + abs(u)): return False
    return True


def highs_tight(lp):
    """HiGHS を許容 1e-9 (主・MIP の実行可能性) で解く。既定の 1e-6 では、1e-7〜1e-10 のずれの行で行を許容内で破る解を最適と
    返すことがある (種 30: 等式を 6.4e-7 破り 1.133、許容 1e-9 なら 12.034。HsTC の追跡、README の末尾)"""
    import highspy
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    for o in ("primal_feasibility_tolerance", "mip_feasibility_tolerance"):
        h.setOptionValue(o, 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    st = {"Optimal": "optimal", "Infeasible": "infeasible"}.get(h.modelStatusToString(h.getModelStatus()), "other")
    return st, (h.getInfo().objective_function_value if st == "optimal" else None)


def scip(lp):
    """SCIP (feastol 1e-9) で解く。pyscipopt がなければ None"""
    try:
        from pyscipopt import Model as SM
    except ImportError:
        return None
    lo, up, c, it, rows, rlo, rup = lp
    m = SM(); m.hideOutput(); m.setParam("numerics/feastol", 1e-9); m.setParam("limits/gap", 1e-9)
    xs = [m.addVar(vtype="I" if it[j] else "C", lb=None if lo[j] == -inf else lo[j], ub=None if up[j] == inf else up[j]) for j in range(len(lo))]
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: m.addCons(e == l)
        else:
            if l > -inf: m.addCons(e >= l)
            if u < inf: m.addCons(e <= u)
    m.setObjective(sum(cc * x for cc, x in zip(c, xs)))
    try:
        m.optimize()
    except Exception:  # SCIP の LP の数値の失敗 (種 983: "unresolved numerical troubles in LP") は参照に使わない
        return None
    st = {"optimal": "optimal", "infeasible": "infeasible"}.get(m.getStatus(), "other")
    return st, (m.getObjVal() if st == "optimal" else None)


def judge(lp, os_, ov, x):
    """既定の HiGHS と食い違ったときの判定 (2026-12-12 から): 参照を HiGHS (許容 1e-9) と SCIP (あれば) にする。
    参照のどれかが最適値を返すなら、当方は最適・解が実行可能・値が参照の最小 + 許容以下でなければ bad。当方が参照の最小より良く
    解が実行可能なら refbad。参照が全部不能なら、当方も不能でなければ bad (当方の解が実行可能なら refbad)。
    返り値は ("ok" | "bad" | "refbad", 参照の一覧)"""
    refs = [("highs1e-9",) + highs_tight(lp)]
    sc = scip(lp)
    if sc is not None:
        refs.append(("scip",) + sc)
    vals = [v for _, st, v in refs if st == "optimal"]
    tol = lambda v: 1e-6 * (1 + abs(v))
    if vals:
        best = min(vals)
        if os_ != "optimal" or not feasible(lp, x) or ov > best + tol(best):
            return "bad", refs
        return ("refbad" if ov < best - tol(best) else "ok"), refs
    if all(st == "infeasible" for _, st, _ in refs):
        if os_ == "infeasible":
            return "ok", refs
        return ("refbad" if os_ == "optimal" and feasible(lp, x) else "bad"), refs
    return "ok", refs  # 参照が決まらない (時間切れなど) ものは数えない


N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; refbad = 0; tolonly = 0; t0 = time.time(); st = {}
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
    if ok:
        continue
    # 既定の HiGHS と食い違ったら、許容を締めた HiGHS と SCIP で判定し直す
    v, refs = judge(lp, os_, ov, x)
    if v == "ok":
        tolonly += 1; print("TOLONLY", s, "highs", hs, hv, "refs", refs, "ours", os_, ov, flush=True)
    elif v == "refbad":
        refbad += 1; print("REFBAD", s, "highs", hs, hv, "refs", refs, "ours", os_, ov, flush=True)
    else:
        bad += 1; print("BAD", s, "highs", hs, hv, "refs", refs, "ours", os_, ov, flush=True)
print(f"bad {bad} of {N} statuses {st} time {time.time() - t0:.1f}" + (f" refbad {refbad}" if refbad else "") + (f" tolonly {tolonly}" if tolonly else ""))
