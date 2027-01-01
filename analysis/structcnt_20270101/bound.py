"""下界と固定の上乗せ (README 1 節の B)。python3 bound.py <pre.mps> <最適値 (前処理後・最小化)> <今の解の値か nan> [構造,...] [LP の秒] [構造ごとの秒]
構造ごとに 1 行の JSON。全部、双対 y が何でも成り立つ下界 L(y) = 定数 + Σ_塊 min (c − A_Rᵀ y) x だけを使う。"""
import json, sys, time
import numpy as np, scipy.sparse as sp, highspy
from scipy.sparse.csgraph import dijkstra
from numba import njit
import detect
INF = 1e20; EPS = 1e-7

def hi(p, rows=None, c=None, tl=60., mip=False):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(tl))
    A = p.A if rows is None else p.A[rows]; l = highspy.HighsLp(); l.num_col_, l.num_row_ = p.n, A.shape[0]
    l.col_cost_ = p.c if c is None else c; l.col_lower_ = p.lo; l.col_upper_ = p.up; l.row_lower_ = p.rl if rows is None else p.rl[rows]; l.row_upper_ = p.ru if rows is None else p.ru[rows]
    A = A.tocsr(); l.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; l.a_matrix_.start_, l.a_matrix_.index_, l.a_matrix_.value_ = A.indptr, A.indices, A.data
    if mip: l.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in p.int]
    h.passModel(l); return h
def rowval(p, y):
    """行の双対の定数部。向きの合わない双対は 0 にする"""
    y = np.where((y > 0) & (p.rl <= -INF), 0, y); y = np.where((y < 0) & (p.ru >= INF), 0, y)
    return y, float((np.where(y > 0, y * np.where(p.rl > -INF, p.rl, 0), 0) + np.where(y < 0, y * np.where(p.ru < INF, p.ru, 0), 0)).sum())
def boxmin(p, d, idx=None):
    lo, up = (p.lo, p.up) if idx is None else (p.lo[idx], p.up[idx]); d = d if idx is None else d[idx]
    d = np.where((np.abs(d) < 1e-9) , 0, d); t = np.where(d > 0, lo, up); bad = (d != 0) & (np.abs(t) >= INF)
    return float(np.where(d != 0, d * np.where(bad, 0, t), 0).sum()) - float(np.abs(d[bad]).sum()) * (0 if (np.abs(d[bad]) < 1e-6).all() else np.inf) if bad.any() else float(np.where(d != 0, d * t, 0).sum())
class Fix:
    """整数列を固定できるかの記録。幅 1 の整数列だけでなく、広い整数列は動ける幅が 0 になったときだけ数える"""
    def __init__(s, p, cuts): s.p = p; s.cuts = cuts; s.f = [np.zeros(p.n, bool) for _ in cuts]
    def rc(s, L, d):
        w = s.p.int & (s.p.up > s.p.lo)
        for f, z in zip(s.f, s.cuts):
            if z is not None and np.isfinite(L): f |= w & (L + np.abs(d) > z + EPS * max(1, abs(z)))
    def vals(s, j, b):
        for f, z in zip(s.f, s.cuts):
            if z is not None: f[j] |= b > z + EPS * max(1, abs(z))
    def copy(s): t = Fix(s.p, s.cuts); t.f = [f.copy() for f in s.f]; return t
    def n(s, sel=None): return [int((f if sel is None else f & sel).sum()) if z is not None else None for f, z in zip(s.f, s.cuts)]

@njit(cache=True)
def kdp(a, c, L, U, cap):
    """Σ a x ∈ [L, U] の 0-1 ナップサックの最小と、各列を 0・1 にしたときの最小。使った重さちょうどの表 (前から・後から)"""
    n = len(a); I = 1e300; F = np.full((n + 1, cap + 1), I); F[0, 0] = 0
    for j in range(n):
        for w in range(cap + 1):
            v = F[j, w]
            if w >= a[j] and F[j, w - a[j]] + c[j] < v: v = F[j, w - a[j]] + c[j]
            F[j + 1, w] = v
    # B[w] = 残りの列で、ここまでの重さが w のときの最小
    B = np.full(cap + 1, I); B[L:U + 1] = 0; m0 = np.full(n, I); m1 = np.full(n, I); x = np.zeros(n)
    best = F[n, L:U + 1].min() if U >= L else I
    w = L + int(np.argmin(F[n, L:U + 1]))
    for j in range(n - 1, -1, -1):
        if F[j, w] <= F[j + 1, w]: pass
        else: x[j] = 1; w -= a[j]
    for j in range(n - 1, -1, -1):
        N = np.full(cap + 1, I)
        for w in range(cap + 1):
            f = F[j, w]; z = B[w]; o = B[w + a[j]] + c[j] if w + a[j] <= cap else I
            if f < I:
                if f + z < m0[j]: m0[j] = f + z
                if f + o < m1[j]: m1[j] = f + o
            N[w] = min(z, o)
        B = N
    return best, x, m0, m1
def toint(a, b):
    for k in range(7):
        q = a * 10.0**k
        if (np.abs(q - np.round(q)) < 1e-7 * np.maximum(1, np.abs(q))).all():
            q = np.round(q).astype(np.int64); g = np.gcd.reduce(np.abs(q)); return q // g, 10.0**k / g
    return None, None

class Sub:
    """塊ごとの整数の部分問題。knap は表 (DP)、ほかは HiGHS のサブ MIP"""
    def __init__(s, p, st, dl):
        s.p = p; s.st = st; r = st["rows"]; b = st["block"]; s.nb = b.max() + 1; o = np.argsort(b, kind="stable"); o = o[b[o] >= 0]; cut = np.searchsorted(b[o], np.arange(s.nb + 1)); s.cols = [o[cut[k]:cut[k + 1]] for k in range(s.nb)]
        fr = b[p.A.indices[p.A.indptr[r]]]; q = np.argsort(fr, kind="stable"); c2 = np.searchsorted(fr[q], np.arange(s.nb + 1)); s.rows = [r[q[c2[k]:c2[k + 1]]] for k in range(s.nb)]; s.h = {}; s.dp = {}; s.gap = 0; s.dl = dl; s.cut = False
    def prep(s, k):
        if k in s.dp or k in s.h: return
        p, C, R = s.p, s.cols[k], s.rows[k]
        if len(R) == 1 and p.bin[C].all() and (p.up[C] > p.lo[C]).all():
            i = R[0]; a0 = np.zeros(p.n); ip = p.A.indptr; a0[p.A.indices[ip[i]:ip[i + 1]]] = p.A.data[ip[i]:ip[i + 1]]; a = a0[C]; q, f = toint(a, None)
            if q is not None:
                ng = q < 0; sh = q[ng].sum(); t = np.abs(q).sum(); L = 0 if p.rl[i] <= -INF else max(0, int(np.ceil(p.rl[i] * f - 1e-6)) - sh); U = t if p.ru[i] >= INF else min(t, int(np.floor(p.ru[i] * f + 1e-6)) - sh)
                flipall = False
                if U == t and L > 0: L, U, flipall = 0, t - L, True      # Σ a x ≥ L は補って ≤ に
                if len(C) * (U + 1) <= 1.5e7: s.dp[k] = (np.abs(q), ng, int(L), int(U), flipall); return
        A = p.A[R][:, C].tocsr(); l = highspy.HighsLp(); l.num_col_, l.num_row_ = len(C), len(R); l.col_cost_ = np.zeros(len(C)); l.col_lower_ = p.lo[C]; l.col_upper_ = p.up[C]; l.row_lower_ = p.rl[R]; l.row_upper_ = p.ru[R]
        l.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; l.a_matrix_.start_, l.a_matrix_.index_, l.a_matrix_.value_ = A.indptr, A.indices, A.data; 
        if p.int[C].any(): l.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in p.int[C]]
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 1e-7); h.passModel(l); s.h[k] = h
    def dpsolve(s, k, d):
        a, ng, L, U, fl = s.dp[k]; c = d[s.cols[k]]; neg = ng ^ fl; cc = np.where(neg, -c, c); base = float(c[neg].sum()); v, x, m0, m1 = kdp(a, cc, L, U, U)
        return base + v, np.where(neg, 1 - x, x), base + np.where(neg, m1, m0), base + np.where(neg, m0, m1)
    def mip(s, k, d, j=None, v=None, lim=10.):
        h = s.h[k]; C = s.cols[k]; h.changeColsCost(len(C), np.arange(len(C), dtype=np.int32), d[C]); h.setOptionValue("time_limit", h.getRunTime() + float(max(.05, min(lim, s.dl - time.time()))))
        if j is not None: h.changeColBounds(j, v, v)
        h.clearSolver(); h.run(); st = h.getModelStatus(); I = h.getInfo(); x = None
        # 整数列がない塊では mip_dual_bound は計算されず 0 のまま返るので使わない
        if st == highspy.HighsModelStatus.kInfeasible: b = np.inf
        elif st == highspy.HighsModelStatus.kOptimal: b = min(I.mip_dual_bound, I.objective_function_value) if s.p.int[C].any() else I.objective_function_value; x = np.array(h.getSolution().col_value)
        else: b = I.mip_dual_bound if s.p.int[C].any() and np.isfinite(I.mip_dual_bound) and I.mip_node_count >= 1 else -np.inf; s.gap += 1; x = np.array(h.getSolution().col_value) if I.primal_solution_status == 2 else None
        if j is not None: h.changeColBounds(j, s.p.lo[C[j]], s.p.up[C[j]])
        return b, x
    def solve(s, d, lpblk, lpx):
        """塊ごとの値 (解き切れなければ LP の値と下界の大きい方) と解"""
        val = np.empty(s.nb); x = lpx.copy(); mm = {}
        for k in range(s.nb):
            if time.time() > s.dl: val[k] = lpblk[k]; s.cut = True; continue
            s.prep(k); C = s.cols[k]
            if k in s.dp: v, xx, m0, m1 = s.dpsolve(k, d); mm[k] = (m0, m1)
            else: v, xx = s.mip(k, d)
            val[k] = max(v, lpblk[k]); 
            if xx is not None and len(xx) == len(C): x[C] = xx
        return val, x, mm

def margnet(p, st, d, x, L, fix, dl, rng):
    """網の min-marginal: 残余の網の最短路。1 動かす費用 = |d_j| + 戻り道。下界なので、途中の容量が 1 より小さくても正しい"""
    r = st["rows"]; m = len(r); pos = np.full(p.m, -1); pos[r] = np.arange(m); fl = 1. - 2 * st["flip"]; rs = st["rs"]; sc = st["sc"]; z = [q for q in fix.cuts if q is not None]; gap = max(z) - L
    A = p.A[r].tocsc(); inn = st["cnt"] > 0; root = m; t = np.full(p.n, root); h = np.full(p.n, root)   # 列 j: 尾 (係数 −)・頭 (係数 +)
    R = A.indices; J = np.repeat(np.arange(p.n), np.diff(A.indptr)); s = np.sign(A.data) * fl[r[R]]; h[J[s > 0]] = R[s > 0]; t[J[s < 0]] = R[s < 0]
    scl = np.where(st["sc"] > 0, st["sc"], 1.)                     # 流れの単位 1 あたりの列の動き
    act = p.A[r] @ x; E = []; tol = 1e-7
    fj = np.flatnonzero(inn)
    up = fj[x[fj] < p.up[fj] - tol]; dn = fj[x[fj] > p.lo[fj] + tol]
    # x_j を増やすと頭の行の値が増え、尾の行の値が減る。行を保つには、頭から出て尾へ戻る道が要る。弧 = 「頭の余りを尾へ移す」逆向き = 尾の不足を…
    # 道の弧 (a → b、費用): a の行の値の超過を b へ移す動き。x_k を減らすと頭が減り尾が増える: 頭 → 尾。x_k を増やす: 尾 → 頭
    e_a = [t[up], h[dn]]; e_b = [h[up], t[dn]]; e_c = [np.maximum(d[up] * scl[up], 0), np.maximum(-d[dn] * scl[dn], 0)]
    # 行の余裕: 超過を根へ捨てる (値が上がってよい)・不足を根から (値が下がってよい)。符号を直した行の向きで
    y = st["y"]; w = y / np.where(rs[r] > 0, rs[r], 1); g = fl[r]
    canup = act < p.ru[r] - tol; candn = act > p.rl[r] + tol      # 元の向きの値が上がれる・下がれる
    pu = np.where(g > 0, canup, candn); pd = np.where(g > 0, candn, canup); c0 = np.abs(w)
    i = np.arange(m); one = np.full(m, root)
    e_a += [i[pu], one[pd]]; e_b += [one[pu], i[pd]]; e_c += [c0[pu] * 0, c0[pd] * 0]
    own = np.concatenate([up, -1 - dn, np.full(pu.sum() + pd.sum(), 1 << 40)]); a = np.concatenate(e_a); b = np.concatenate(e_b); c = np.concatenate(e_c) + 1e-13; k = a != b; a, b, c, own = a[k], b[k], c[k], own[k]; o = np.lexsort((c, b, a)); a, b, c, own = a[o], b[o], c[o], own[o]; key = a.astype(np.int64) * (m + 1) + b; k = np.ones(len(a), bool); k[1:] = (a[1:] != a[:-1]) | (b[1:] != b[:-1]); G = sp.csr_matrix((c[k], (a[k], b[k])), shape=(m + 1, m + 1))
    todo = np.zeros(p.n, bool)
    for f, q in zip(fix.f, fix.cuts):
        if q is not None: todo |= ~f
    cand = np.flatnonzero(todo & inn & p.int & (p.up > p.lo)); src = []; dst = []; sg = []
    a0 = x[cand] <= p.lo[cand] + tol; a1 = x[cand] >= p.up[cand] - tol; cand, a0 = cand[a0 | a1], a0[a0 | a1]
    S = np.where(a0, h[cand], t[cand]); T = np.where(a0, t[cand], h[cand]); base = np.where(a0, np.maximum(d[cand], 0), np.maximum(-d[cand], 0))
    # x ≤ u y を目的に入れた 0-1 の y: y = 0 なら弧が閉じ、流れの分を回り道させる
    V = st.get("vb"); ns = len(cand); wt = np.ones(ns)
    if V is not None:
        yv, xv = V; q = todo[yv] & (x[xv] > p.lo[xv] + tol); yv, xv = yv[q], xv[q]
        S = np.concatenate([S, t[xv]]); T = np.concatenate([T, h[xv]]); base = np.concatenate([base, np.zeros(len(xv))]); wt = np.concatenate([wt, (x[xv] - p.lo[xv]) / scl[xv]]); cand = np.concatenate([cand, yv])
    us = rng.permutation(np.unique(S)); seen = np.zeros(m + 1, bool); byS = np.argsort(S, kind="stable"); SS = S[byS]
    # 閉じる弧そのものは道に使わせない: 弧 (x を増やす向き) は S→T そのものなので、y の行は x の容量に余りがあると自分を通る。その分は下で別に外す
    S = S.astype(np.int64); ch = max(1, int(2e6 // (m + 1)))
    lim = max(gap, 0) * 1.0001 + 1e-6
    self_ = []; GD = G.data; done = 0
    for q in range(0, len(us), ch):
        if time.time() > dl: break
        u = us[q:q + ch]; D = dijkstra(G, directed=True, indices=u, limit=np.inf if V is not None else lim); seen[u] = True
        for kk, v in enumerate(u):
            e = byS[np.searchsorted(SS, v):np.searchsorted(SS, v, side="right")]; e1 = e[e < ns]; fix.vals(cand[e1], L + base[e1] + D[kk, T[e1]])
            for e2 in e[e >= ns]:
                xx = xv[e2 - ns]; dd = D[kk, T[e2]]
                if x[xx] < p.up[xx] - tol and v != T[e2]: self_.append(e2); continue   # 自分の弧 (増やす向き) が残る。下で外して解き直す
                fix.vals(cand[e2:e2 + 1], np.array([L + dd * wt[e2]]))
    for e2 in rng.permutation(np.array(self_, int)):
        if time.time() > dl: break
        q = S[e2] * (m + 1) + T[e2]; r0 = np.searchsorted(key, q); r1 = np.searchsorted(key, q, side="right"); alt = c[r0:r1][own[r0:r1] != xv[e2 - ns]]; i0, i1 = G.indptr[S[e2]], G.indptr[S[e2] + 1]; g0 = i0 + int(np.flatnonzero(G.indices[i0:i1] == T[e2])[0]); old = GD[g0]; GD[g0] = alt.min() if len(alt) else 1e30
        D = dijkstra(G, directed=True, indices=S[e2], limit=lim / wt[e2]); GD[g0] = old; v = D[T[e2]]; fix.vals(cand[e2:e2 + 1], np.array([L + (np.inf if v >= 1e29 else v * wt[e2])])); done += 1
    cov = float(seen[S].mean()) if len(S) else 1.0
    return cov * (1 - len(self_) / max(1, len(S))) + done / max(1, len(S))

def run(p, name, st, lp, opt, ub, sec, rng):
    T0 = time.time(); r = st["rows"]; inS = np.zeros(p.m, bool); inS[r] = True; Rr = ~inS; b = st["block"]; nb = b.max() + 1; out = dict(st=name)
    step = lp["step"]; cuts = [None if ub is None else ub - step, opt - step]; w = p.int & (p.up > p.lo); insi = w & (b >= 0)
    AR = p.A[Rr]; ART = AR.T.tocsr(); yR = lp["y"][Rr].copy(); ip = np.array(p.rl); 
    slp = hi(p, r, np.zeros(p.n), tl=max(5, sec)); base = Fix(p, cuts); base.rc(lp["L"], lp["d"]); base0 = base.copy(); ours = base.copy(); rl, ru = p.rl[Rr], p.ru[Rr]
    if name == "net":
        f = (p.len == 2) & ~p.eq & Rr; i = np.flatnonzero(f); a = p.A.indptr[i]; j1, j2 = p.A.indices[a], p.A.indices[a + 1]; v1, v2 = p.A.data[a], p.A.data[a + 1]; Y = []; X = []
        for y, x, vy, vx in ((j1, j2, v1, v2), (j2, j1, v2, v1)):
            q = p.bin[y] & (b[y] < 0) & (b[x] >= 0) & (p.lo[x] == 0) & (((p.ru[i] == 0) & (vx > 0) & (vy < 0)) | ((p.rl[i] == 0) & (vx < 0) & (vy > 0))); Y.append(y[q]); X.append(x[q])
        Y, X = np.concatenate(Y), np.concatenate(X); st["vb"] = (Y, X) if len(Y) else None
    best = -np.inf; bestLP = -np.inf; dl = T0 + sec; sub = None if name == "net" else Sub(p, st, dl); lam = 1.; bad = 0; it = 0; seen = None; out["its"] = 0; bx = None; ybest = yR.copy()
    while True:
        k = (yR > 0) & (rl <= -INF) | (yR < 0) & (ru >= INF); yR = np.where(k, 0, yR); con = float(np.where(yR > 0, yR * np.where(rl > -INF, rl, 0), yR * np.where(ru < INF, ru, 0)).sum()); d = p.c - ART @ yR; d[np.abs(d) < 1e-11] = 0
        slp.changeColsCost(p.n, np.arange(p.n, dtype=np.int32), d); slp.setOptionValue("time_limit", slp.getRunTime() + float(max(1, dl - time.time() + (10 if it == 0 else 0)))); slp.run()
        if slp.getModelStatus() != highspy.HighsModelStatus.kOptimal: 
            if it and slp.getModelStatus() in (highspy.HighsModelStatus.kUnbounded, highspy.HighsModelStatus.kUnboundedOrInfeasible) and time.time() < dl and lam > 1e-3: lam *= .3; yR = ybest + lam / lam0 * dy; out["unb"] = out.get("unb", 0) + 1; continue
            out["stop"] = str(slp.getModelStatus()).split(".")[-1]; break
        s = slp.getSolution(); x = np.array(s.col_value); dd = np.array(s.col_dual); yS = np.array(s.row_dual); Ll = con + slp.getInfo().objective_function_value
        base.rc(Ll, dd); ours.rc(Ll, dd); bestLP = max(bestLP, Ll)
        if name == "net":
            L = Ll; nf = int((np.abs(x - np.round(x)) > 1e-6)[p.int & (b >= 0)].sum())
            if it == 0: out["fracint"] = nf
            st["y"] = yS; fix_t = time.time(); left = dl - fix_t
            if (it % 10 == 0) and np.isfinite(L):
                cov = margnet(p, st, dd, x, L, ours, fix_t + (left * .4 if it == 0 else left * .15), rng); seen = cov if seen is None else seen
        else:
            lpb = np.bincount(b[b >= 0], (d * x)[b >= 0], nb); lpblk = lpb - 1e-9 * np.maximum(1, np.abs(lpb)); val, xi, mm = sub.solve(d, lpblk, x); L = con + float(val.sum()) + (Ll - con - float(lpb.sum()))
            if it == 0: out["blk_gain"] = int((val > lpb + 1e-6 * np.maximum(1, np.abs(lpb))).sum())
            for k, (m0, m1) in mm.items():
                C = sub.cols[k]; ours.vals(C, L - val[k] + np.maximum(m0, m1))      # どちらか一方が値、もう一方が反対の値
            ours.rc(L, 0 * d); x = xi
        if it == 0: out["L0"] = L; out["cut0"] = bool(sub and sub.cut); fx0 = ours.copy(); out["t0"] = round(time.time() - T0, 1)
        if L > best + 1e-9 * max(1, abs(best)) if np.isfinite(best) else np.isfinite(L): 
            if L > best + 1e-4 * max(1e-9, opt - lp["L"]): bad = 0
            best = L; ybest = yR.copy(); bd = (d, L, val if sub else None, x)
        else: bad += 1
        back = bad >= 5
        if back: lam *= .5; bad = 0; d, L, _, x = bd; yR = ybest.copy()
        if it == 0 and sub and not (sub.cut):   # 最初の双対で、表のない塊の min-marginal を乱数の順に
            out["mm0"] = margmip(p, sub, d, L, val, xi, ours, T0 + sec * .5, rng)
            fx0 = ours.copy()
        it += 1; out["its"] = it; end = dl if sub is None or not sub.h else T0 + sec * .8
        if time.time() > end or lam < 1e-3 or it >= 300 or not len(yR) or opt - best < 1e-7 * max(1, abs(opt)): break
        act = AR @ x; g = np.where(yR > 0, rl - act, np.where(yR < 0, ru - act, np.where(act < rl, rl - act, np.where(act > ru, ru - act, 0)))); g = np.where(np.isfinite(g) & (np.abs(g) < INF), g, 0); nn = float(g @ g)
        if nn < 1e-14: break
        t = lam * max(opt - L, 1e-6 * max(1, abs(opt))) / nn; y2 = yR + t * g; eq = rl == ru; y2 = np.where(~eq & (yR > 0) & (y2 < 0) | ~eq & (yR < 0) & (y2 > 0), 0, y2); lam0 = lam; dy = y2 - ybest; yR = y2
    if sub and np.isfinite(best) and it > 1 and not sub.cut and sub.h: out["mm1"] = margmip(p, sub, bd[0], bd[1], bd[2], bd[3], ours, dl, rng)
    n = int(w.sum()); den = opt - lp["L"]; ok = den > 1e-6 * max(1, abs(opt))
    if best > opt + 1e-6 * max(1, abs(opt)) + 1e-6: out["over"] = best - opt    # 下界が最適値を越えた = 誤り
    if "L0" in out:
        out.update(L1=best, bestLP=bestLP, gain0=(out["L0"] - lp["L"]) / den if ok else None, gain1=(best - max(lp["L"], bestLP)) / den if ok else None, nint=n, inside=int(insi.sum()), rc0=base0.n(), st0=fx0.n(), rc1=base.n(), st1=ours.n(), subgap=sub.gap if sub else 0, cut=bool(sub and sub.cut), cov=seen)
    out["sec"] = round(time.time() - T0, 1); return out
def margmip(p, sub, d, L, val, x, fix, dl, rng):
    """サブ MIP の塊の min-marginal。まだ固定できない列を乱数の順に、反対の値にして解く。見た列の割合と、見た中で固定できた数を返す"""
    todo = np.zeros(p.n, bool)
    for f, q in zip(fix.f, fix.cuts):
        if q is not None: todo |= ~f
    lst = [(k, i) for k in sub.h for i, j in enumerate(sub.cols[k]) if todo[j] and p.int[j] and p.up[j] - p.lo[j] == 1]; n0 = len(lst); hit = [0, 0]; cnt = 0
    for q in rng.permutation(n0):
        if time.time() > dl: break
        k, i = lst[q]; j = sub.cols[k][i]; v = p.lo[j] if x[j] > (p.lo[j] + p.up[j]) / 2 else p.up[j]; b, _ = sub.mip(k, d, i, v, lim=3.); b = L - val[k] + max(b, val[k]); cnt += 1; bf = [bool(f[j]) for f in fix.f]; fix.vals(np.array([j]), np.array([b])); hit = [h + (bool(f[j]) and not o) for h, f, o in zip(hit, fix.f, bf)]
    return dict(todo=n0, seen=cnt, hit=[int(h) for h in hit])
def objstep(p):
    """目的が必ずこの刻みになる (0 なら刻みなし)"""
    k = p.c != 0
    if not k.any() or not p.int[k].all(): return 0.
    q, f = toint(p.c[k], None); return 0. if q is None else 1 / f
def main():
    f, opt, ub = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]); names = sys.argv[4].split(",") if len(sys.argv) > 4 and sys.argv[4] != "-" else None; tl = float(sys.argv[5]) if len(sys.argv) > 5 else 120; sec = float(sys.argv[6]) if len(sys.argv) > 6 else 60
    pn = f.split("/")[-1][:-4]; p = detect.load(f); ub = None if np.isnan(ub) else ub; t = time.time(); h = hi(p, tl=tl); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
        h = hi(p, tl=tl); h.setOptionValue("solver", "ipm"); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: print(json.dumps(dict(problem=pn, st="LP", err=str(h.getModelStatus())))); return
    s = h.getSolution(); y, con = rowval(p, np.array(s.row_dual)); d = p.c - p.A.T @ y; L = h.getInfo().objective_function_value; x = np.array(s.col_value); lp = dict(L=L, y=y, d=np.array(s.col_dual), step=objstep(p) * (1 - 1e-6))
    print(json.dumps(dict(problem=pn, st="LP", L=L, opt=opt, ub=ub, step=lp["step"], sec=round(time.time() - t, 1), chk=con + boxmin(p, d), n=p.n, m=p.m, nint=int(p.int.sum()), warn=bool(L > opt + 1e-6 * max(1, abs(opt))))), flush=True)
    S, _ = detect.all_(p)
    for k, st in S.items():
        if names and k not in names: continue
        if k == "net" and not (st["info"]["two"]): continue
        try: o = run(p, k, st, lp, opt, ub, sec, np.random.default_rng(1))
        except Exception as e:
            import traceback; o = dict(st=k, err=traceback.format_exc()[-400:])
        print(json.dumps(dict(problem=pn, **o)), flush=True)
if __name__ == "__main__": main()
