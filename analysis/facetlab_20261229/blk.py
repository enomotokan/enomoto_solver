"""塊 (行の小さな組) の整数の点の凸包に、LP 解が入っているかを列の生成で測る道具 (local cuts の考え方)。
塊 = 選んだ行 + その列に掛かるほかの行の緩め (塊の外の列は、境界のうち行をいちばん緩くする値に置く)。
LP 解で境界に張り付いている 0-1 列は、その値に固定してよい (境界の面の上の点は、面の中の整数の点だけで書けるので、入っているかの答えは変わらない)。"""
import highspy, numpy as np, glob, os, sys
INF = highspy.kHighsInf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../bound18_20261229")
from mlib import load, arrays, rows_of
class Inst:
    def __init__(s, root, name):
        f = [g for g in glob.glob(f"{root}/{name}@*_x.txt")]
        if not f: raise FileNotFoundError(name)
        s.pre = f[0][:-6]; s.name = name; s.h = load(s.pre + ".mps"); s.a = arrays(s.h); s.R = rows_of(s.a); s.x = np.loadtxt(s.pre + "_x.txt", ndmin=1); a = s.a
        s.lb, s.ub, s.rl, s.ru = a["lb"], a["ub"], a["rl"], a["ru"]; s.isint = a["integ"] != 0; s.bin = s.isint & (s.lb == 0) & (s.ub == 1); s.x = np.clip(s.x, s.lb, s.ub)
        s.fx = s.bin & ((s.x < 1e-7) | (s.x > 1 - 1e-7)); s.fix = np.round(s.x)          # 固定してよい列
        s.fr = ~s.fx & (s.lb < s.ub); s.C = [[] for _ in range(a["n"])]
        for i, (c, v) in enumerate(s.R):
            for j in c[s.fr[c]].tolist(): s.C[j].append(i)
        s.kind = [s.rk(i) for i in range(a["m"])]
    def rk(s, i):
        """行の種類: clq (クリーク・集合分割), vub (2 列), eq/kn (0-1 だけ), int (一般整数あり), mix (連続列あり)"""
        c, v = s.R[i]
        if len(c) <= 1: return "one"
        if s.bin[c].all():
            q = abs(v[0]); pos = (v > 0).sum(); neg = (v < 0).sum()
            if (abs(v) == q).all() and ((s.ru[i] / q <= 1 - neg + 1e-9) or (-s.rl[i] / q <= 1 - pos + 1e-9)): return "clq"
            return "vub" if len(c) == 2 else "eq" if s.rl[i] == s.ru[i] else "kn"
        if len(c) == 2 and s.bin[c].any(): return "vub"
        return "int" if s.isint[c].all() else "mix"
    def proj(s, i, S, free):
        """行 i を列の集合 S に落とす (free = 固定しない列)。外の固定列は面の値、外の分数の列は境界で緩める"""
        c, v = s.R[i]; m = S[c]; lo = hi = 0.0; o = ~m
        fx = o & s.fx[c] & free; lo = hi = float((v[fx] * s.fix[c[fx]]).sum()); g = o & ~fx; cg, vg = c[g], v[g]
        with np.errstate(invalid="ignore"):
            if len(cg): lo += float(np.where(vg > 0, vg * s.lb[cg], vg * s.ub[cg]).sum()); hi += float(np.where(vg > 0, vg * s.ub[cg], vg * s.lb[cg]).sum())
        return c[m], v[m], s.rl[i] - hi if hi < INF and s.rl[i] > -INF else -INF, s.ru[i] - lo if lo > -INF and s.ru[i] < INF else INF
class Block:
    """rows = 塊の行の番号。aux: ほかの行の緩めも入れる。full: 張り付いた 0-1 列も固定しない (有効なカットを作る用)"""
    def __init__(b, s, rows, aux=True, maxaux=400):
        b.s = s; b.rows = rows; S = np.zeros(s.a["n"], bool)
        for i in rows: S[s.R[i][0]] = True
        S &= s.fr
        if aux:  # 変数の上限の行 (2 列) の相手の 0-1 列も入れる
            for j in np.flatnonzero(S).tolist():
                for i in s.C[j]:
                    if s.kind[i] == "vub" and not s.bin[j]: S[s.R[i][0]] = True
            S &= s.fr
        b.J = np.flatnonzero(S); b.S = S; b.k = len(b.J); b.id = {int(j): t for t, j in enumerate(b.J)}; b.L = []; b.aux = 0; free = True
        own = set(rows); cand = {}
        for i in rows: b.L.append(s.proj(i, S, free))
        if aux:
            for j in b.J.tolist():
                for i in s.C[j]:
                    if i not in own: cand[i] = cand.get(i, 0) + 1
            for i, q in sorted(cand.items(), key=lambda t: -t[1]):
                if q < 2 or b.aux >= maxaux: break
                c, v, l, u = s.proj(i, S, free)
                lo = np.where(v > 0, v * s.lb[c], v * s.ub[c]).sum(); hi = np.where(v > 0, v * s.ub[c], v * s.lb[c]).sum()
                if (u < INF and hi > u + 1e-9) or (l > -INF and lo < l - 1e-9): b.L.append((c, v, l, u)); b.aux += 1
        b.lo = s.lb[b.J].copy(); b.up = s.ub[b.J].copy(); b.xs = s.x[b.J]; b.cap = False; x = b.xs; b.rays = []
        b.up[b.up > 1e7] = INF; b.lo[b.lo < -1e7] = -INF; b.lo0, b.up0 = b.lo.copy(), b.up.copy()   # 大きすぎる境界は無いものとみなす (緩め。1e12 の箱では 1e-11 の係数が効いて誤る)
        ok = {(t, q): True for t in range(b.k) for q in (1, -1)}
        for c, v, l, u in b.L:
            for j, z in zip(c, v):
                t = b.id[int(j)]
                if u < INF: ok[t, 1 if z > 0 else -1] = False
                if l > -INF: ok[t, -1 if z > 0 else 1] = False
        for t in range(b.k):  # 無限の境界は箱で切り、1 列だけの無限の方向は別に入れる。カットの右辺は、持ち上げのときに箱なしで取り直す
            w = 100 * max(1.0, abs(x[t]))
            if b.up[t] == INF: b.up[t] = max(x[t], b.lo[t] if b.lo[t] > -INF else 0) + w; b.cap = True; b.rays += [(t, 1)] if ok[t, 1] else []
            if b.lo[t] == -INF: b.lo[t] = min(x[t], b.up[t]) - w; b.cap = True; b.rays += [(t, -1)] if ok[t, -1] else []
        b.w = 1 / np.maximum(1.0, np.minimum(abs(x - b.lo), abs(b.up - x)) * 1.0); b.int = s.isint[b.J]
    def oracle(b):
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 1e-9); h.setOptionValue("time_limit", 5.0)
        h.setOptionValue("mip_feasibility_tolerance", 1e-9); h.setOptionValue("primal_feasibility_tolerance", 1e-9)
        lp = highspy.HighsLp(); lp.num_col_ = b.k; lp.num_row_ = len(b.L); lp.col_cost_ = np.zeros(b.k); lp.col_lower_ = b.lo; lp.col_upper_ = b.up; lp.sense_ = highspy.ObjSense.kMaximize
        lp.row_lower_ = np.array([r[2] for r in b.L]); lp.row_upper_ = np.array([r[3] for r in b.L]); lp.integrality_ = [highspy.HighsVarType.kInteger if i else highspy.HighsVarType.kContinuous for i in b.int]
        st = np.cumsum([0] + [len(r[0]) for r in b.L]); lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; lp.a_matrix_.start_ = st
        lp.a_matrix_.index_ = np.array([b.id[int(j)] for r in b.L for j in r[0]], dtype=np.int32); lp.a_matrix_.value_ = np.array([float(v) for r in b.L for v in r[1]]); h.passModel(lp); I = np.arange(b.k, dtype=np.int32)
        def f(c):
            h.changeColsCost(b.k, I, np.asarray(c, float)); h.clearSolver(); h.run(); st = h.getModelStatus(); inf = h.getInfo(); assert st != highspy.HighsModelStatus.kNotset
            if st == highspy.HighsModelStatus.kInfeasible: return "inf", None, None
            v = np.array(h.getSolution().col_value); v = np.where(b.int, np.round(v), v) if len(v) else v
            return ("ok" if st == highspy.HighsModelStatus.kOptimal else "lim"), v, inf.mip_dual_bound if b.int.any() else inf.objective_function_value
        return f
    def points(b, mx=16):
        """0-1 だけで少ない列なら全部の点を並べる"""
        if b.k > mx or not (b.int & (b.lo == 0) & (b.up == 1)).all(): return None
        P = ((np.arange(1 << b.k)[:, None] >> np.arange(b.k)) & 1).astype(float); ok = np.ones(len(P), bool)
        for c, v, l, u in b.L: a = P[:, [b.id[int(j)] for j in c]] @ v; ok &= (a >= l - 1e-7) & (a <= u + 1e-7)
        return P[ok]
    def dist(b, tol=1e-6, maxit=300, tl=20.0):
        """x* から凸包までの重みつき L1 距離と、分けている式 (π, π0)。戻り: 状態 in/out/lim/inf, 距離の下からの見積もり, π, π0, 回数"""
        import time; t0 = time.time(); P = b.points(); f = None; k = b.k
        if P is not None and len(P) == 0: return "inf", 0, None, None, 0
        m = highspy.Highs(); m.setOptionValue("output_flag", False); m.setOptionValue("threads", 1); I = np.arange(k + 1, dtype=np.int32)
        for t in range(k): m.addRow(b.xs[t], b.xs[t], 0, np.array([], np.int32), np.array([]))
        m.addRow(1.0, 1.0, 0, np.array([], np.int32), np.array([]))
        for t in range(k):
            for q in (1.0, -1.0): m.addCol(b.w[t], 0, INF, 1, np.array([t], np.int32), np.array([q]))
        add = lambda v: m.addCol(0.0, 0, INF, k + 1, I, np.append(v, 1.0))
        if P is None:
            f = b.oracle(); st, v, _ = f(np.zeros(k))
            if v is None or len(v) == 0: return st, 0, None, None, 0
            add(v)
        else: add(P[np.argmin(((P - b.xs) ** 2).sum(1))])
        for t, q in b.rays: m.addCol(0.0, 0, INF, 1, np.array([t], np.int32), np.array([float(q)]))
        best = (0.0, None, None)
        for it in range(maxit):
            m.run(); assert m.getModelStatus() == highspy.HighsModelStatus.kOptimal, m.getModelStatus()  # スレッド数の違う Highs が同じプロセスにあると、黙って解かずに返る
            y = np.array(m.getSolution().row_dual); z = m.getInfo().objective_function_value; pi, p0 = y[:k], -y[k]
            if z < tol: return "in", 0.0, None, None, it
            if P is not None: a = P @ pi; q = int(np.argmax(a)); mx = a[q]; v = P[q]; st = "ok"
            else:
                st, v, mx = f(pi)
                if v is None or len(v) == 0: return "lim", *best, it
            lbd = float(pi @ b.xs - mx)
            if lbd > best[0]: best = (lbd, pi.copy(), float(mx))
            if mx - p0 < 1e-7 or (z - best[0] < 0.02 * z): return ("out" if best[0] > tol else "in"), *best, it
            if float(pi @ v) - p0 < 1e-9: return ("out" if best[0] > tol else "lim"), *best, it
            add(v)
            if P is not None:
                for q in np.argsort(-a)[1:4]:
                    if a[q] - p0 > 1e-7: add(P[q])
            if time.time() - t0 > tl: return "lim", *best, it
        return "lim", *best, maxit
