"""点と射線の LP (PRLP) から、葉の全部で成り立つカットを作り、根の LP に足して値の伸びを見る (依頼の 2 の (b))。
python vpc.py 接頭辞 葉のファイルの印(own|opt|k 番) 出力の接頭辞 [--rounds=30] [--secs=60] [--maxcut=0]
入力: 診断 ENOMOTO_MIP_DISJLEAF_DUMP の `接頭辞.mps` (根の LP、既定のカットの行つき) と `接頭辞.<印>.leaves`。
式は論文 (arXiv 2207.13619) の考え方から自分で書いた (akazachk/vpc のコードは写していない)。
根の頂点を原点とする非基底の空間で、葉 t の最適基底の円錐 (点 p^t と射線 r) を含む半空間 α y >= β を求める。
  1 段目: β = 1 で min w α (w = 全部 1、葉の点の 1 つ 1 つ)。2 段目: 今の LP の解 y* を一番深く切る向き (正規化 α q - β = 1、q = 点の平均 + 射線の平均)。
どのカットも葉の LP ごとに min α x を解き直し、右辺をその最小まで下げてから使う (数値の誤差で葉の解を切らないため)。"""
import json, sys, time
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sl, highspy
pre, tag, outp = sys.argv[1:4]; o = dict(a[2:].split("=") for a in sys.argv[4:]); RMAX = int(o.get("rounds", 30)); SECS = float(o.get("secs", 60)); MAXC = int(o.get("maxcut", 0))
INF = highspy.kHighsInf; BS = highspy.HighsBasisStatus; T0 = time.time()
def quiet():
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("presolve", "off"); h.setOptionValue("solver", "simplex"); return h
h = quiet(); assert h.readModel(pre + ".mps") != highspy.HighsStatus.kError
lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.zeros(n, dtype=np.uint8))
cl, cu, rl, ru, c = (np.array(v) for v in (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_, lp.col_cost_)); off = lp.offset_
M = lp.a_matrix_; A = (sp.csc_matrix if M.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((M.value_, M.index_, M.start_), shape=(m, n)).tocsc(); Ar = A.tocsr()
it = lambda H: H.getInfo().simplex_iteration_count  # noqa: E731
h.run(); z = h.getInfo().objective_function_value; ITR = it(h)
G = sp.hstack([A, -sp.identity(m)]).tocsc()  # A x - s = 0
def stat(H):
    b = H.getBasis(); s = H.getSolution(); return np.array([int(v) for v in b.col_status] + [int(v) for v in b.row_status]), np.array(s.col_value), np.array(s.row_value)
LO, BA, UP, ZE = int(BS.kLower), int(BS.kBasic), int(BS.kUpper), int(BS.kZero)
def side(st, x, s, lo, up):
    """非基底の向き: 下限にいれば +1、上限なら -1、固定なら 0 (どちらにも動けない)、基底は 0"""
    v = np.concatenate([x, s]); d = np.where(st == LO, 1, np.where(st == UP, -1, 0)); nb = st != BA
    d = np.where(nb & (d == 0) & (np.abs(v - lo) <= np.abs(v - up)), 1, d); d = np.where(nb & (d == 0), -1, d)
    return np.where(nb & (up - lo > 1e-9), d, 0)
st0, x0, s0 = stat(h); LB, UB = np.concatenate([cl, rl]), np.concatenate([cu, ru]); d0 = side(st0, x0, s0, LB, UB); N0 = np.flatnonzero(d0); K = len(N0)
# y = D x + e (非基底の列は境界からの距離、行は活動量の境界からの距離)
E = sp.vstack([sp.identity(n), Ar]).tocsr()[N0]; D = sp.diags(d0[N0].astype(float)) @ E; e = -np.where(d0[N0] > 0, LB[N0], UB[N0]) * d0[N0]
# 葉
L = []
for l in open(f"{pre}.{tag}.leaves"):
    t = l.split(); lo, up = cl.copy(), cu.copy()
    for q in t[2:]:
        j, v = (q.split("<") if "<" in q else q.split(">")); j, v = int(j), float(v)
        if "<" in q: up[j] = min(up[j], v)
        else: lo[j] = max(lo[j], v)
    L.append((float(t[0]), lo, up))
P, R, zl, LH = [], [], [], []; b0 = h.getBasis(); IL = 0; idx = np.arange(n, dtype=np.int32)
for lb, lo, up in L:
    h.changeColsBounds(n, idx, lo, up); h.setBasis(b0); h.run(); IL += it(h)
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: print("葉が解けない", h.getModelStatus()); continue
    zl.append(h.getInfo().objective_function_value); LH.append((lo, up, h.getBasis())); st, x, s = stat(h); P.append(D @ x + e)
    d = side(st, x, s, np.concatenate([lo, rl]), np.concatenate([up, ru])); N = np.flatnonzero(d); B = np.flatnonzero(st == BA)
    assert len(B) == m, (len(B), m)
    lu = sl.splu(G[:, B]); X = np.zeros((n + m, 0)); cols = []
    for a in range(0, len(N), 512):
        Q = N[a:a + 512]; W = -lu.solve((G[:, Q] @ sp.diags(d[Q].astype(float))).toarray()); F = np.zeros((n, len(Q))); k = B < n; F[B[k]] = W[k]
        c1 = np.flatnonzero(Q < n); F[Q[c1], c1] = d[Q[c1]]; Y = D @ F; Y[np.abs(Y) < 1e-9] = 0; cols.append(sp.csr_matrix(Y.T))
    r = sp.vstack(cols).tocsr(); R.append(r)
h.changeColsBounds(n, idx, cl, cu)
R = sp.vstack(R).tocsr(); nr = np.sqrt(np.asarray(R.multiply(R).sum(axis=1)).ravel()); R = (sp.diags(1 / np.maximum(nr, 1e-300)) @ R).tocsr()[nr > 1e-9]
R.data = np.round(R.data, 10); R = R.tocsr(); R.eliminate_zeros(); _, u = np.unique(np.round(R @ np.random.default_rng(1).random(K), 9), return_index=True); R = R[np.sort(u)]  # 同じ射線をまとめる
P = np.array(P); lmin = min(zl); tgen = time.time() - T0
print(f"n {n} m {m} 非基底 {K} 葉 {len(P)} 射線 {R.shape[0]} 非零 {R.nnz} z {z + 0:.6f} 葉の最小 {lmin:.6f} (ソルバー {min(l[0] for l in L):.6f}) {tgen:.1f}s", flush=True)
C, IPR, ICHK = [], 0, 0  # カット (係数 x の空間, 右辺)
hc = quiet(); hc.passModel(h.getLp()); hc.changeColsIntegrality(n, idx, np.zeros(n, dtype=np.uint8)); hc.run()
hv = quiet(); hv.passModel(h.getLp()); hv.changeColsIntegrality(n, idx, np.zeros(n, dtype=np.uint8))
def add(al, be):
    """α y >= β を x の式にし、右辺を葉の LP の最小まで下げて (足りなければ) 足す。切る量が小さければ捨てる"""
    global ICHK
    a = np.asarray(D.T @ al).ravel(); be = be - al @ e; mx = np.abs(a).max()
    if mx < 1e-12: return False
    a, be = a / mx, be / mx; a[np.abs(a) < 1e-9] = 0; v = np.inf; hv.changeColsCost(n, idx, a)
    for lo, up, bb in LH:
        hv.changeColsBounds(n, idx, lo, up); hv.setBasis(bb); hv.run(); ICHK += it(hv)
        if hv.getModelStatus() != highspy.HighsModelStatus.kOptimal: return False
        v = min(v, hv.getInfo().objective_function_value - hv.getLp().offset_)
    be = v - 1e-7 * max(1, abs(v)); xc = np.array(hc.getSolution().col_value)
    if a @ xc > be - 1e-6 * np.linalg.norm(a): return False
    C.append((a, be)); k = np.flatnonzero(a); pend.append((k, a[k], be)); return True
pend = []
def flush():
    for k, v, be in pend: hc.addRow(be, INF, len(k), k.astype(np.int32), v)
    pend.clear(); hc.run(); return hc.getInfo().objective_function_value
def prlp(eq):
    H = quiet(); H.setOptionValue("time_limit", 30.0); q = highspy.HighsLp()
    if eq is None: X = sp.vstack([sp.csr_matrix(P), R]).tocsr(); lo = np.r_[np.ones(len(P)), np.zeros(R.shape[0])]; up = np.full(len(lo), INF); nv = K
    else:
        X = sp.hstack([sp.vstack([sp.csr_matrix(P), R, sp.csr_matrix(eq)]), sp.csr_matrix(np.r_[-np.ones(len(P)), np.zeros(R.shape[0]), -1.0][:, None])]).tocsr(); nv = K + 1
        lo = np.r_[np.zeros(len(P) + R.shape[0]), 1.0]; up = np.r_[np.full(len(P) + R.shape[0], INF), 1.0]
    q.num_col_, q.num_row_ = nv, X.shape[0]; q.col_cost_ = np.zeros(nv); q.col_lower_ = np.full(nv, -INF); q.col_upper_ = np.full(nv, INF); q.row_lower_, q.row_upper_ = lo, up
    q.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; q.a_matrix_.start_, q.a_matrix_.index_, q.a_matrix_.value_ = X.indptr, X.indices, X.data; H.passModel(q); return H, nv
def solve(H, nv, w):
    global IPR
    H.changeColsCost(nv, np.arange(nv, dtype=np.int32), w); H.run(); IPR += max(it(H), 0); return np.array(H.getSolution().col_value) if H.getModelStatus() == highspy.HighsModelStatus.kOptimal else None
g = lambda v: (v - z) / (lmin - z) if lmin > z + 1e-9 else float("nan")  # noqa: E731
xint = np.array(lp.integrality_).astype(int) != 0 if len(lp.integrality_) else np.zeros(n, bool); nf = int(np.sum(np.abs(x0 - np.round(x0))[xint] > 1e-6)); MAXC = MAXC or max(nf, 1)
trace = []; H, nv = prlp(None); order = np.argsort(zl)
for w in [np.ones(K)] + [P[t] for t in order]:
    if len(C) >= MAXC or time.time() - T0 - tgen > SECS / 2: break
    al = solve(H, nv, w)
    if al is not None: add(al, 1.0)
v1 = flush(); n1 = len(C); print(f"1 段目: カット {n1} 本 (小数の列 {nf})、LP {v1:.6f}、葉の最小までの {g(v1):.3f}", flush=True); t1 = time.time() - T0
q0 = P.mean(0) + np.asarray(R.mean(axis=0)).ravel(); H, nv = prlp(q0); v = v1
for k in range(RMAX):
    if time.time() - T0 - t1 > SECS or g(v) > 0.99: break
    y = D @ np.array(hc.getSolution().col_value) + e; al = solve(H, nv, np.r_[y, -1.0])
    if al is None or al[:-1] @ y - al[-1] > -1e-7 or not add(al[:-1], al[-1]): break
    v = flush(); trace.append(v)
print(f"2 段目: カット {len(C)} 本、LP {v:.6f}、葉の最小までの {g(v):.3f}、PRLP の反復 {IPR}、確かめの反復 {ICHK}、{time.time() - T0:.1f}s", flush=True)
r = dict(prefix=pre.split("/")[-1], tag=tag, n=n, m=m, K=K, leaves=len(P), rays=R.shape[0], nnz=R.nnz, z=z, lmin=lmin, nfrac=nf, n1=n1, v1=v1, g1=g(v1), n2=len(C), v2=v, g2=g(v), trace=trace, it_leaf=IL, it_prlp=IPR, it_chk=ICHK, secs=time.time() - T0,
         dens=float(np.mean([np.count_nonzero(a) for a, _ in C]) / n) if C else None)
def write(H, f):
    H.changeColsIntegrality(n, idx, np.array([1 if b else 0 for b in xint], dtype=np.uint8)); H.setOptionValue("write_solution_style", 0); H.writeModel(f)
def mk(rows, f):
    H = quiet(); H.readModel(pre + ".mps")
    for a, be in rows: k = np.flatnonzero(a); H.addRow(be, INF, len(k), k.astype(np.int32), a[k])
    H.writeModel(f)
mk([], outp + "_base.mps"); mk(C, outp + "_cut.mps"); mk(C[:n1], outp + "_cut1.mps"); mk([(c, lmin - off - 1e-7 * max(1, abs(lmin)))], outp + "_obj.mps")
np.savez_compressed(outp + "_cuts.npz", a=np.array([a for a, _ in C]), b=np.array([b for _, b in C])); print("JSON " + json.dumps(r))
