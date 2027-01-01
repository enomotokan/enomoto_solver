"""対照 L (README 3 節): python3 ctl.py <置く所> <問題> <構造> <最適値> <解の値か nan> <LP の秒> <構造の秒> [2 = 2 段目も]。bound.run をそのまま走らせ、使った双対と固定を横取りして調べる"""
import json, sys, time
import numpy as np, highspy
from numba import njit
import bound, detect

@njit(cache=True)
def prop(q0, ip, ix, av, rl, ru, cp, ci, lo, up, isint, tl, tj, to, tu, cap):
    """行の活動量の範囲から境界を縮める。矛盾なら True。変えた境界は tj, to, tu に積む。q0 = 始めに見る行"""
    m = len(ip) - 1; inq = np.zeros(m, np.bool_); Q = list(q0); h = 0; nt = 0; work = 0
    for i in q0: inq[i] = True
    bad = False
    while h < len(Q) and not bad:
        i = Q[h]; h += 1; inq[i] = False; a, b = ip[i], ip[i + 1]; work += b - a
        if work > cap: break
        mn = 0.; mx = 0.; nmn = 0; nmx = 0
        for k in range(a, b):
            v = av[k]; j = ix[k]; l = v * lo[j] if v > 0 else v * up[j]; u = v * up[j] if v > 0 else v * lo[j]
            if l < -1e19: nmn += 1
            else: mn += l
            if u > 1e19: nmx += 1
            else: mx += u
        t = 1e-6 * max(1., abs(ru[i]) if ru[i] < 1e20 else 1., abs(rl[i]) if rl[i] > -1e20 else 1.)
        if (nmn == 0 and mn > ru[i] + t) or (nmx == 0 and mx < rl[i] - t): bad = True; break
        for k in range(a, b):
            v = av[k]; j = ix[k]; l0 = lo[j]; u0 = up[j]
            if u0 - l0 < 1e-9: continue
            nl = l0; nu = u0
            if ru[i] < 1e20:
                l = v * l0 if v > 0 else v * u0; inf = l < -1e19
                if nmn == 0 or (nmn == 1 and inf):
                    z = (ru[i] + t * .1 - (mn if inf else mn - l)) / v
                    if v > 0: nu = min(nu, z)
                    else: nl = max(nl, z)
            if rl[i] > -1e20:
                u = v * u0 if v > 0 else v * l0; inf = u > 1e19
                if nmx == 0 or (nmx == 1 and inf):
                    z = (rl[i] - t * .1 - (mx if inf else mx - u)) / v
                    if v > 0: nl = max(nl, z)
                    else: nu = min(nu, z)
            if isint[j]: nl = np.ceil(nl - 1e-6); nu = np.floor(nu + 1e-6)
            g = 0.5 if isint[j] else max(1e-3 * (u0 - l0) if u0 - l0 < 1e19 else 0., 1e-3)
            if nl > l0 + g or nu < u0 - g:
                if nl > nu + 1e-6 * max(1., abs(nl)): bad = True; break
                tj[nt] = j; to[nt] = l0; tu[nt] = u0; nt += 1
                if nl > l0 + g: lo[j] = nl
                if nu < u0 - g: up[j] = max(nu, lo[j])
                for r in range(cp[j], cp[j + 1]):
                    if not inq[ci[r]]: inq[ci[r]] = True; Q.append(ci[r])
                if nt >= len(tj) - 1: return False, nt
                # 自分の活動量は次に見るときに作り直す
                if not inq[i]: inq[i] = True; Q.append(i)
                mn = 0.; mx = 0.; nmn = 0; nmx = 0
                for kk in range(a, b):
                    vv = av[kk]; jj = ix[kk]; l = vv * lo[jj] if vv > 0 else vv * up[jj]; u = vv * up[jj] if vv > 0 else vv * lo[jj]
                    if l < -1e19: nmn += 1
                    else: mn += l
                    if u > 1e19: nmx += 1
                    else: mx += u
                work += b - a
    return bad, nt
def system(p, duals, z):
    """元の行 + 目的の打ち切り + 被約費用の行"""
    import scipy.sparse as sp
    X = [p.c]; ub = [z]
    for L, d in duals:
        d = np.where(np.abs(d) < 1e-9, 0, d); e = np.where(d > 0, p.lo, np.where(d < 0, p.up, 0)); 
        if (np.abs(e) >= 1e20).any(): continue
        X.append(d); ub.append(z - L + float(d @ e) + 1e-7 * max(1, abs(z)))
    A = sp.vstack([p.A, sp.csr_matrix(np.array(X))]).tocsr(); A.sort_indices(); C = A.tocsc(); k = len(X)
    return A, C, np.r_[p.rl, np.full(k, -np.inf)], np.r_[p.ru, ub], len(X) - 1
def probe(p, A, C, rl, ru, cols, tl, known=()):
    lo, up = p.lo.copy(), p.up.copy(); T = 4 * p.n + 1000; tj = np.zeros(T, np.int64); to = np.zeros(T); tu = np.zeros(T); ip, ix, cp, ci = (a.astype(np.int64) for a in (A.indptr, A.indices, C.indptr, C.indices)); f = lambda q, cap=2e7: prop(q, ip, ix, A.data, rl, ru, cp, ci, lo, up, p.int, 0, tj, to, tu, cap)
    b, _ = f(np.arange(A.shape[0]), 1e9); got = set(); t = time.time(); seen = set()
    if b: return set(cols), len(cols), True      # 打ち切り値より良い解がないことが、伝播だけで分かった
    for rnd in range(2):
        for j in cols:
            if time.time() - t > tl: break
            if up[j] - lo[j] < .5: got.add(j); seen.add(j); continue
            if j in got or up[j] - lo[j] > 1.5: seen.add(j); continue
            seen.add(j)
            for v in (lo[j], up[j]):
                l0, u0 = lo[j], up[j]; lo[j] = up[j] = v; b, nt = f(ci[cp[j]:cp[j + 1]])
                for k in range(nt - 1, -1, -1): lo[tj[k]] = to[k]; up[tj[k]] = tu[k]
                lo[j], up[j] = l0, u0
                if b:
                    lo[j] = up[j] = l0 + u0 - v; got.add(j); f(ci[cp[j]:cp[j + 1]]); break
    return got, len(seen), False
def capture(p, name, st, lp, opt, ub, sec, rng):
    F = []; D = []; Fi, Rc = bound.Fix.__init__, bound.Fix.rc
    def ini(s, *a): Fi(s, *a); F.append(s)
    def rc(s, L, d):
        if s is F[0] and np.isfinite(L): D.append((L, np.array(d)))
        Rc(s, L, d)
    bound.Fix.__init__, bound.Fix.rc = ini, rc
    try: o = bound.run(p, name, st, lp, opt, ub, sec, rng)
    finally: bound.Fix.__init__, bound.Fix.rc = Fi, Rc
    base = F[0]; ours = max(F, key=lambda f: sum(x.sum() for x in f.f)); pick = sorted({0, max(range(len(D)), key=lambda i: D[i][0]), *np.linspace(0, len(D) - 1, 11).astype(int).tolist()}); return o, base, ours, [D[i] for i in pick]
def cpsat(p, A, rl, ru, cols, tl):
    from ortools.sat.python import cp_model
    if not p.int.all(): return None, "連続の列あり"
    if (np.abs(p.lo) > 1e9).any() or (np.abs(p.up) > 1e9).any(): return None, "境界なし"
    M = cp_model.CpModel(); x = [M.NewIntVar(int(a), int(b), "") for a, b in zip(p.lo, p.up)]
    for i in range(A.shape[0]):
        a, b = A.indptr[i], A.indptr[i + 1]; v = A.data[a:b]; J = A.indices[a:b]; q, f = bound.toint(v, None)
        if i >= p.m or q is None:      # 被約費用の行など: 係数を丸め、丸めの分だけ右辺をゆるめる
            f = 1e7 / max(1e-300, np.abs(v).max()); q = np.round(v * f).astype(np.int64); sl = float((np.abs(q - v * f) * np.maximum(np.abs(p.lo[J]), np.abs(p.up[J]))).sum()) + 1
        else: sl = 0.
        lo = -2**62 if rl[i] <= -1e20 else int(np.ceil(rl[i] * f - sl - 1e-6)); up = 2**62 if ru[i] >= 1e20 else int(np.floor(ru[i] * f + sl + 1e-6)); M.AddLinearConstraint(sum(int(c) * x[j] for c, j in zip(q, J)), lo, up)
    lit = {j: M.NewBoolVar("") for j in cols}
    for j, l in lit.items(): M.Add(x[j] == int(p.up[j])).OnlyEnforceIf(l); M.Add(x[j] == int(p.lo[j])).OnlyEnforceIf(l.Not())
    got = set(); t = time.time(); seen = 0; one = max(.2, tl / max(1, 2 * len(cols)))
    for j in cols:
        if time.time() - t > tl: break
        seen += 1
        for l in (lit[j], lit[j].Not()):
            M.ClearAssumptions(); M.AddAssumption(l); s = cp_model.CpSolver(); s.parameters.num_workers = 1; s.parameters.linearization_level = 0; s.parameters.max_time_in_seconds = one
            if s.Solve(M) == cp_model.INFEASIBLE: got.add(j); break
    return (got, seen), None
def ctl(p, name, st, lp, opt, ub, sec, rng, two=False):
    o, base, ours, D = capture(p, name, st, lp, opt, ub, sec, rng); r = []
    for i, z in enumerate(base.cuts):
        if z is None: r.append(None); continue
        cols = np.flatnonzero(ours.f[i] & ~base.f[i]).tolist(); rng.shuffle(cols)
        A, C, rl, ru, nr = system(p, D, z); t = time.time(); got, seen, allb = probe(p, A, C, rl, ru, cols, max(sec, 20)); q = dict(struct=len(cols), seen=seen, L1=len(got & set(cols)), rows=nr, all=allb, sec=round(time.time() - t, 1))
        if two:
            left = [j for j in cols if j not in got and p.up[j] - p.lo[j] == 1]; s, why = cpsat(p, A, rl, ru, left, max(sec, 20)) if left else ((set(), 0), None); q["L2"] = why if s is None else [len(s[0]), s[1], len(left)]
        r.append(q)
    o["ctl"] = r; return o, base, ours, D
def main():
    S, pn, k, opt, ub, tl, sec = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), float(sys.argv[7]); p = detect.load(f"{S}/pre/{pn}.mps"); h = bound.hi(p, tl=tl); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: h = bound.hi(p, tl=tl); h.setOptionValue("solver", "ipm"); h.run()
    s = h.getSolution(); lp = dict(L=h.getInfo().objective_function_value, y=bound.rowval(p, np.array(s.row_dual))[0], d=np.array(s.col_dual), step=bound.objstep(p) * (1 - 1e-6)); st = detect.all_(p)[0][k]
    print(json.dumps(dict(problem=pn, **ctl(p, k, st, lp, opt, None if np.isnan(ub) else ub, sec, np.random.default_rng(1), len(sys.argv) > 8)[0]), default=float, ensure_ascii=False))
if __name__ == "__main__": main()
