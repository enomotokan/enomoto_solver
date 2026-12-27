"""書き出した根 (ENOMOTO_MIP_DEBUG_DUMP_ROOT_X) で linesearchRounding を外で再現し、始点・中心・列の順を差し替えて比べる。
python3 offline.py 接頭辞 (接頭辞.mps・_x0.txt・_x.txt)。中心: HiGHS の IPX (費用 0、前処理なし、centring あり/なし)。伝播は行の活動量だけの素朴な形"""
import sys, time, numpy as np, highspy
from numba import njit
pre = sys.argv[1]; h = highspy.Highs(); h.silent(); h.readModel(pre + ".mps"); lp = h.getLp()
n, m = lp.num_col_, lp.num_row_
h.ensureColwise() if hasattr(h, "ensureColwise") else None
A = lp.a_matrix_; import scipy.sparse as sp
M = sp.csc_matrix((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(m, n)) if A.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(m, n)).tocsc()
R = M.tocsr(); lo0, up0 = np.array(lp.col_lower_), np.array(lp.col_upper_); rlo, rup = np.array(lp.row_lower_), np.array(lp.row_upper_)
isint = np.array([t == highspy.HighsVarType.kInteger for t in lp.integrality_])
x0 = np.loadtxt(pre + "_x0.txt"); x1 = np.loadtxt(pre + "_x.txt"); ints = np.flatnonzero(isint)
S = sp.csc_matrix((np.sign(M.data), M.indices, M.indptr), shape=M.shape)
up_l = np.zeros(n, int); dn_l = np.zeros(n, int)
C = M.tocoo(); pos = C.data > 0; fu, fl = np.isfinite(rup)[C.row], np.isfinite(rlo)[C.row]
np.add.at(up_l, C.col, np.where(pos, fu, fl)); np.add.at(dn_l, C.col, np.where(pos, fl, fu))
@njit(cache=True)
def prop(js, r, lo, up, isint, rp, rj, rv, cp, ci, rlo, rup):
    m = len(rlo); q = np.empty(m, np.int64); inq = np.zeros(m, np.bool_)
    for k in range(-1, len(js)):
        qh = qt = 0; cnt = 0
        if k < 0:
            for i in range(m): q[i] = i; inq[i] = True
            cnt = m; qt = 0
        else:
            j = js[k]
            if lo[j] == up[j]: continue
            v = max(min(r[j], up[j]), lo[j]); lo[j] = up[j] = v
            for t in range(cp[j], cp[j + 1]):
                i = ci[t]
                if not inq[i]: inq[i] = True; q[(qh + cnt) % m] = i; cnt += 1
        w = 0
        while cnt > 0 and w < 300 * m:
            w += 1; i = q[qh]; qh = (qh + 1) % m; cnt -= 1; inq[i] = False
            mn = 0.0; mx = 0.0; nmn = 0; nmx = 0
            for t in range(rp[i], rp[i + 1]):
                a = rv[t]; l = lo[rj[t]]; u = up[rj[t]]
                b1 = a * l if a > 0 else a * u; b2 = a * u if a > 0 else a * l
                if np.isfinite(b1): mn += b1
                else: nmn += 1
                if np.isfinite(b2): mx += b2
                else: nmx += 1
            if (nmn == 0 and mn > rup[i] + 1e-6 * max(1, abs(rup[i]))) or (nmx == 0 and mx < rlo[i] - 1e-6 * max(1, abs(rlo[i]))): return k, i
            for t in range(rp[i], rp[i + 1]):
                a = rv[t]; jj = rj[t]; l = lo[jj]; u = up[jj]; nl = l; nu = u
                if l == u: continue
                b1 = a * l if a > 0 else a * u; b2 = a * u if a > 0 else a * l
                if np.isfinite(rup[i]):
                    s = mn - b1 if (nmn == 0) else (mn if (nmn == 1 and not np.isfinite(b1)) else -np.inf)
                    if np.isfinite(s):
                        z = (rup[i] - s) / a
                        if a > 0: nu = min(nu, z)
                        else: nl = max(nl, z)
                if np.isfinite(rlo[i]):
                    s = mx - b2 if (nmx == 0) else (mx if (nmx == 1 and not np.isfinite(b2)) else np.inf)
                    if np.isfinite(s):
                        z = (rlo[i] - s) / a
                        if a > 0: nl = max(nl, z)
                        else: nu = min(nu, z)
                if isint[jj]: nl = np.ceil(nl - 1e-6); nu = np.floor(nu + 1e-6)
                if nl > nu + 1e-6 * max(1, abs(nu)): return k, i
                if isint[jj]: ch = nl > l + .5 or nu < u - .5
                else:
                    g = 1e-3 * max(1.0, min(u - l, 1e6)); ch = nl > l + g or nu < u - g or (not np.isfinite(l) and np.isfinite(nl)) or (not np.isfinite(u) and np.isfinite(nu))
                if ch:
                    lo[jj] = max(l, min(nl, nu)); up[jj] = min(u, max(nl, nu))
                    for tt in range(cp[jj], cp[jj + 1]):
                        i2 = ci[tt]
                        if not inq[i2]: inq[i2] = True; q[(qh + cnt) % m] = i2; cnt += 1
                    # 行の活動量は次の番で取り直す
                    if not inq[i]: inq[i] = True; q[(qh + cnt) % m] = i; cnt += 1
                    break
    return len(js), -1
def center(centring):
    g = highspy.Highs(); g.silent(); g.passModel(lp)
    g.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * n)); g.changeColsCost(n, np.arange(n, dtype=np.int32), np.zeros(n))
    for k, v in dict(presolve="off", solver="ipx", ipm_iteration_limit=200, run_crossover="off", run_centring=centring, threads=1).items(): g.setOptionValue(k, v)
    t = time.time(); g.run(); print("center: centring", centring, g.getModelStatus(), f"{time.time()-t:.1f}s"); return np.array(g.getSolution().col_value)
def line(name, p1, p2, js, d=True):
    a = 0.0; k = 0; out = []
    while a < 1:
        r = np.zeros(n); r[ints] = np.floor((1 - a) * p1[ints] + a * p2[ints] + .5)
        U = (up_l == 0) & isint & d; D = (dn_l == 0) & ~(up_l == 0) & isint & d
        r[U] = np.ceil(np.maximum(p1, p2)[U] - 1e-6); r[D] = np.floor(np.minimum(p1, p2)[D] + 1e-6)
        act = isint & ~U & ~D & (r != np.floor(p2 + .5)); T = (r[act] + .5 + 1e-6 - p1[act]) / np.abs(p2[act] - p1[act])
        T = T[(T > a + 1e-2)]; k += 1
        c, row = prop(js, r, lo0.copy(), up0.copy(), isint, R.indptr, R.indices, R.data, M.indptr, M.indices, rlo, rup)
        out.append((round(a, 3), c, row))
        if row < 0: print(name, "FOUND all fixed at point", k, "alpha", round(a, 4), "last", out[-4:]); return a
        if not act.any(): break
        a = min(1.0, T.min()) if len(T) else 1.0
    print(name, "none after", k, "points; (alpha, 止まった順位, 行)", out[:3], out[len(out)//2], out[-1], "最も進んだ", max(out, key=lambda z: z[1])); return None
if __name__ == "__main__":
    print("rows", m, "cols", n, "ints", len(ints), "free ints", int((lo0 < up0)[ints].sum()), "one-side lock ints", int(((up_l == 0) | (dn_l == 0))[ints].sum()))
    for ce in ("on", "off"):
        c = center(ce == "on"); np.save(f"{pre}_c{ce}.npy", c)
        for sn, s in (("x0", x0), ("x", x1)):
            line(f"[center {ce}, start {sn}, index order]", s, c, ints)
            f = np.abs(c - np.round(c))
            line(f"[center {ce}, start {sn}, near-integer order]", s, c, ints[np.argsort(np.abs(s - np.round(s))[ints], kind="stable")])
