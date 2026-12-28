"""集合詰めの行 Σ x ≤ 1 (0-1 列だけ、係数 1) を「全部 0」にして伝播 (元の行だけ) し、実行不能なら Σ x = 1 に上げられる。その本数を数える。
python3 spp0.py <問題.mps> [秒の上限]   → 名前 集合詰めの行 試した行 上げられる行 上げた行のうち LP 解が Σx<1 の行 (LP は元の問題) LP の値 上げた後の LP の値"""
import sys, time, os, numpy as np, scipy.sparse as sp, highspy
f = sys.argv[1]; T = float(sys.argv[2]) if len(sys.argv) > 2 else 60.; inf = highspy.kHighsInf
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(f); lp = h.getLp()
m, n = lp.num_row_, lp.num_col_; A = lp.a_matrix_; t = (np.array(A.value_), np.array(A.index_), np.array(A.start_))
R = (sp.csc_matrix(t, shape=(m, n)).tocsr() if lp.a_matrix_.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix(t, shape=(m, n))); C = R.tocsc()
rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_); L0, U0 = np.array(lp.col_lower_), np.array(lp.col_upper_)
I = np.array([v != highspy.HighsVarType.kContinuous for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool); B = I & (L0 == 0) & (U0 == 1)
def prop(l, u, q):
    """行ごとの境界の伝播。矛盾なら True"""
    inq = set(q); cnt = 0
    while q:
        i = q.pop(0); inq.discard(i); cnt += 1
        if cnt > 20000: return False
        s, e = R.indptr[i], R.indptr[i + 1]; J = R.indices[s:e]; a = R.data[s:e]; p = a > 0
        lo = np.where(p, a * l[J], a * u[J]); hi = np.where(p, a * u[J], a * l[J]); li, hi_i = np.isinf(lo).sum(), np.isinf(hi).sum(); ls, hs = lo[np.isfinite(lo)].sum(), hi[np.isfinite(hi)].sum()
        tol = 1e-6 * max(1, abs(ru[i]) if ru[i] < inf else 1, abs(rl[i]) if rl[i] > -inf else 1)
        if (li == 0 and ls > ru[i] + tol) or (hi_i == 0 and hs < rl[i] - tol): return True
        nu, nl = u[J].copy(), l[J].copy()
        for side, fin, tot, k, b in ((1, lo, ls, li, ru[i]), (0, hi, hs, hi_i, rl[i])):
            if abs(b) >= inf or k > 1: continue
            r = np.where(np.isfinite(fin), tot - np.where(np.isfinite(fin), fin, 0), tot) if k == 0 else np.where(np.isfinite(fin), np.nan, tot)
            v = (b - r) / a; ok = np.isfinite(v); up = ok & (p == bool(side)); dn = ok & (p != bool(side)); nu[up] = np.minimum(nu[up], v[up]); nl[dn] = np.maximum(nl[dn], v[dn])
        z = I[J]; nu[z] = np.floor(nu[z] + 1e-6); nl[z] = np.ceil(nl[z] - 1e-6)
        w = np.where(np.isfinite(u[J] - l[J]), np.maximum(1e-3 * (u[J] - l[J]), 1e-6), 1e-3); chu = nu < u[J] - w; chl = nl > l[J] + w
        for k in np.nonzero(chu | chl)[0]:
            j = J[k]
            if chu[k]: u[j] = nu[k]
            if chl[k]: l[j] = nl[k]
            if l[j] > u[j] + 1e-6 * max(1, abs(u[j])): return True
            for r2 in C.indices[C.indptr[j]:C.indptr[j + 1]]:
                if r2 not in inq: inq.add(r2); q.append(r2)
    return False
S = []
for i in range(m):
    s, e = R.indptr[i], R.indptr[i + 1]
    if e - s >= 2 and ru[i] == 1 and rl[i] <= 0 and np.all(R.data[s:e] == 1) and B[R.indices[s:e]].all(): S.append(i)
t0 = time.time(); up = []; tr = 0; l, u = L0.copy(), U0.copy(); base = prop(l, u, list(range(m))) if R.nnz < 2e6 else False
for i in S:
    if base or time.time() - t0 > T: break
    J = R.indices[R.indptr[i]:R.indptr[i + 1]]; tr += 1; l2, u2 = l.copy(), u.copy()
    if l2[J].max() > .5: continue
    u2[J] = 0
    if prop(l2, u2, sorted({r for j in J for r in C.indices[C.indptr[j]:C.indptr[j + 1]]})): up.append(i)
z = z2 = float("nan"); viol = 0
if up:
    h.setOptionValue("time_limit", 60.); lp.integrality_ = []; h.passModel(lp); h.run(); z = h.getObjectiveValue(); x = np.array(h.getSolution().col_value); viol = sum(R[i].dot(x)[0] < 1 - 1e-6 for i in up)
    for i in up: h.changeRowBounds(i, 1., 1.)
    h.run(); z2 = h.getObjectiveValue()
print(os.path.basename(f)[:-4], len(S), tr, len(up), viol, f"{z:.8g} {z2:.8g}", f"{time.time()-t0:.1f}s", [lp.row_names_[i] for i in up[:6]], flush=True)
