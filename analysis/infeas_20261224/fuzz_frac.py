"""分母のある係数・大きい係数の小さな MIP を乱数で作り、分数化・整数化の取り違えによる誤りを探す (`src/mip/hnf.rs` の `to_rat` の検査用)。
    python3 fuzz_frac.py 問題数 [開始の種]
どの問題も、先に決めた整数の点 x0 を通るように作る (右辺は有理数で厳密に計算してから丸める) ので、「実行不能」は必ず誤り。
最適値は x0 の値と、HiGHS の点のうち元の行を有理数で確かめて破れが丸めの大きさのものとで比べる。HNFPRE が途中で「実行不能」と言った回も数える
(先に見つけた解があると答えには出ない)。"""
import os, random, sys, tempfile
from fractions import Fraction as F
import highspy
from enomoto_solver import Model
inf = float("inf")
DEN = [1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 25, 27, 40, 100, 125, 240, 365, 720, 1000]


def gen(seed):
    g = random.Random(seed)
    n, m = g.randint(3, 14), g.randint(1, 6)
    up = [g.choice([1, 1, 2, 5, 20, 100]) for _ in range(n)]
    it = [g.random() < 0.95 for _ in range(n)]
    x0 = [g.randint(0, u) for u in up]
    den = g.sample(DEN, 2)
    def coef(big):
        d = g.choice(den)
        v = F(g.randint(1, 40 * d), d) if not big else F(g.randint(1, 10 ** g.randint(3, 7) * d), d)
        if big and g.random() < 0.3:   # 整数のごく近く (整数とみなしてはいけない値)
            v = F(round(v)) + F(1, g.choice([1000, 10000, 100000]))
        return v if g.random() < 0.7 else -v
    cb = g.random() < 0.3
    c = [coef(cb and g.random() < 0.5) if g.random() < 0.8 else F(0) for _ in range(n)]
    rows = []
    for _ in range(m):
        js = g.sample(range(n), g.randint(2, min(n, 8)))
        nb = g.choice([0, 0, 1, 1, 2, len(js)])
        r = [(j, coef(k < nb)) for k, j in enumerate(js)]
        a = sum(v * x0[j] for j, v in r)
        t = g.choice([0, 0, 0, 1, 2])
        rows.append((r, a if t != 2 else None, a if t != 1 else None))
    return up, it, x0, c, rows


def viol(up, x, rows):
    """丸めた係数の行の、右辺と活動の大きさに対する破れの最大 (厳密に計算)"""
    w = 0.0
    for r, l, u in rows:
        a = sum(F(float(v)) * F(x[j]) for j, v in r)
        if l is not None: w = max(w, float(F(float(l)) - a))
        if u is not None: w = max(w, float(a - F(float(u))))
    return w


def highs(up, it, c, rows):
    h = highspy.Highs(); K = highspy.kHighsInf
    for o, v in (("output_flag", False), ("mip_rel_gap", 0.0), ("mip_abs_gap", 0.0), ("threads", 1), ("time_limit", 10.0), ("mip_feasibility_tolerance", 1e-9), ("primal_feasibility_tolerance", 1e-9)):
        h.setOptionValue(o, v)
    for j, u in enumerate(up):
        h.addVar(0.0, float(u)); h.changeColCost(j, float(c[j]))
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in rows:
        h.addRow(-K if l is None else float(l), K if u is None else float(u), len(r), [j for j, _ in r], [float(v) for _, v in r])
    h.run()
    return [round(v) if it[j] else v for j, v in enumerate(h.getSolution().col_value)]


def ours(up, it, c, rows):
    M = Model()
    xs = [M.add_variable(int if i else float, 0.0, float(u)) for u, i in zip(up, it)]
    M.set_objective(sum(float(a) * x for a, x in zip(c, xs)))
    for r, l, u in rows:
        e = sum(float(v) * xs[j] for j, v in r)
        M.add_constraint(e == float(l) if l == u else e >= float(l) if u is None else e <= float(u))
    s = M.solve(threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1")), mip_rel_gap=0.0, time_limit=20.0)
    return s.status, s.objective


if __name__ == "__main__":
    N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0
    os.environ["ENOMOTO_MIP_LOG"] = "1"
    keep = os.dup(2); inff = []; worse = []; hnf = []; other = []; ran = 0
    for s in range(st, st + N):
        up, it, x0, c, rows = gen(s)
        f = tempfile.TemporaryFile(mode="w+", errors="replace"); os.dup2(f.fileno(), 2)
        stt, z = ours(up, it, c, rows); os.dup2(keep, 2); f.seek(0); t = f.read()
        ran += "HNFPRE" in t
        if any(l.startswith("HNFPRE: round") and "infeasible true" in l for l in t.splitlines()): hnf.append(s)
        if stt == "infeasible": inff.append(s); print("INFEASIBLE", s, flush=True); continue
        if stt != "optimal": other.append((s, stt)); continue
        val = lambda x: float(sum(F(float(a)) * F(v) for a, v in zip(c, x)))
        best = val(x0)
        hx = highs(up, it, c, rows)
        if len(hx) == len(up) and viol(up, hx, rows) <= 1e-9 and all(-1e-9 <= v <= u + 1e-9 for v, u in zip(hx, up)): best = min(best, val(hx))
        if z > best + 1e-6 * max(1.0, abs(best)): worse.append(s); print("WORSE", s, z, best, flush=True)
    print(f"done {N} 開始 {st} HNFPRE が動いた {ran} / 誤って実行不能: HNFPRE {len(hnf)} {hnf[:20]} 答え {len(inff)} {inff[:20]} / 最適値が悪い {len(worse)} {worse[:20]} / 結論なし {len(other)} {other[:10]}")
