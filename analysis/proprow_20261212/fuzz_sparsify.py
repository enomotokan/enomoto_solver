"""PROPROW s (プロービングの前の疎化の 2 分け) を狙った乱数の MIP で HiGHS と最適値を突き合わせる: python fuzz_sparsify.py 問題数 [開始の種]
(HEAD5 の 2026-12-12 の依頼: 「行を書き換える所に効くもの多め」)。等式を数本作り、ほかの行を「等式の倍 (整数・分数・負) + 数列のずれ」で作る
(疎化で非零が減る (a) と、連続列だけが消える (b) の両方が出るように、等式の列の一部を連続列にする)。係数のごく小さい列 (1e-7〜1e-10) や
無限の境界も混ぜる (小さい係数を消すときの安全側の幅と、境界が無限の列の扱いを通す)。行は ≤・≥・等式・範囲を混ぜ、元の点 x0 で満たすように右辺を置く。
食い違い (状態か最適値) と、当方の解が元の行・境界・整数性を満たさないものを bad と数える (analysis/pregd_20261128/fuzz_domcol.py と同じ判定)。"""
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


def highs_tight(lp):
    """HiGHS を実行可能性の許容 1e-9 (primal_feasibility_tolerance・mip_feasibility_tolerance) で解く"""
    import highspy
    lo, up, c, it, rows, rlo, rup = lp
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    h.setOptionValue("primal_feasibility_tolerance", 1e-9); h.setOptionValue("mip_feasibility_tolerance", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup): h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run(); return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def feasible(lp, x, tol=1e-6):
    lo, up, c, it, rows, rlo, rup = lp
    for j, v in enumerate(x):
        if v < lo[j] - tol or v > up[j] + tol or (it[j] and abs(v - round(v)) > tol): return False
    for r, l, u in zip(rows, rlo, rup):
        a = sum(v * x[j] for j, v in r)
        if a < l - tol * (1 + abs(l)) or a > u + tol * (1 + abs(u)): return False
    return True


N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
bad = 0; refbad = 0; t0 = time.time(); st = {}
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
    if not ok:
        # HsTC の提案 (README の種 30 の節): HiGHS は行を既定の許容 1e-6 の内側で破った解を返しうる (1e-7 のずれの列)。食い違ったら
        # 許容 1e-9 で解き直した値と比べる
        hs9, hv9 = highs_tight(lp)
        if hs9 == "Optimal" and os_ == "optimal" and abs(ov - hv9) <= 1e-6 * (1 + abs(hv9)) and feasible(lp, x):
            ok = True; tightfix = locals().get("tightfix", 0) + 1; print("TIGHTOK", s, hv, hv9, ov, flush=True)
        elif hs9 == "Infeasible" and os_ == "infeasible":
            ok = True; print("TIGHTOK", s, hs, hs9, os_, flush=True)
    if not ok and hs == "Optimal" and os_ == "optimal" and ov < hv - 1e-6 * (1 + abs(hv)) and feasible(lp, x):
        refbad += 1; print("REFBAD", s, hs, hv, os_, ov, flush=True)
    elif not ok:
        bad += 1; print("BAD", s, hs, hv, os_, ov, flush=True)
print(f"bad {bad} of {N} statuses {st} time {time.time() - t0:.1f}" + (f" refbad {refbad}" if refbad else ""))
