"""丸めた点の破れの量 (整数列を丸めた値に固定し、連続列は上下限のままの行の活動の範囲で測る) を α の全区間で計算し、通る区間の順位を見る:
CLS_DIR=書き出しの置き場 python3 diag/viol.py 中心.txt ..."""
import runpy, sys, os, numpy as np
fs = sys.argv[1:]; D = os.environ["CLS_DIR"] + "/"; sys.argv = ["x", D + "irish0"]
g = runpy.run_path(os.path.dirname(os.path.abspath(__file__)) + "/../offline.py", run_name="x"); globals().update({k: v for k, v in g.items() if not k.startswith("__")})
U = (up_l == 0) & isint; L = (dn_l == 0) & ~(up_l == 0) & isint
MP = M.maximum(0).tocsr(); MN = (-M).maximum(0).tocsr(); nr = np.sqrt(np.asarray(M.multiply(M).sum(1)).ravel()); nr[nr == 0] = 1
lf = np.where(np.isfinite(lo0), lo0, -1e15); uf = np.where(np.isfinite(up0), up0, 1e15)
def V(r):
    l = lf.copy(); u = uf.copy(); l[ints] = u[ints] = np.clip(r[ints], lo0[ints], up0[ints])
    mn = MP @ l - MN @ u; mx = MP @ u - MN @ l
    v = np.maximum(0, np.maximum(np.where(np.isfinite(rup), mn - rup, 0), np.where(np.isfinite(rlo), rlo - mx, 0))); v[v < 1e-6] = 0
    return (v > 0).sum(), (v / nr).sum(), v.sum()
for f in fs:
    c = np.loadtxt(D + f); act = isint & ~U & ~L & (np.floor(c + .5) != np.floor(x0 + .5))
    with np.errstate(all="ignore"): t = np.where(c > x0, (np.floor(x0 + .5) + .5 - x0) / (c - x0), (x0 - np.floor(x0 + .5) + .5) / (x0 - c))[act]
    A = np.unique(np.round(np.r_[0, t[(t > 0) & (t < 1)], 1], 9)); B = (A[:-1] + A[1:]) / 2; T = []
    for mid in B:
        r = np.zeros(n); r[ints] = np.floor((1 - mid) * x0[ints] + mid * c[ints] + .5); r[U] = np.ceil(np.maximum(x0, c)[U] - 1e-6); r[L] = np.floor(np.minimum(x0, c)[L] + 1e-6)
        T.append(V(r))
    T = np.array(T); print(f, "区間", len(B), "V の範囲", T.min(0), T.max(0))
    print("  α ごと", [(round(B[i], 3), *np.round(T[i], 2)) for i in np.linspace(0, len(B) - 1, 14).astype(int)])
    for k, nm in enumerate(("破れた行の数", "正規化した和", "和")):
        o = np.argsort(T[:, k], kind="stable"); best = []; hit = None
        for q, i in enumerate(o[:1200], 1):
            mid = B[i]; r = np.zeros(n); r[ints] = np.floor((1 - mid) * x0[ints] + mid * c[ints] + .5); r[U] = np.ceil(np.maximum(x0, c)[U] - 1e-6); r[L] = np.floor(np.minimum(x0, c)[L] + 1e-6)
            if prop(ints, r, lo0.copy(), up0.copy(), isint, R.indptr, R.indices, R.data, M.indptr, M.indices, rlo, rup)[1] < 0: hit = (q, round(mid, 4), T[i, k]); break
        print("  ", nm, "の小さい順: 最初に通る (順位, α, V)", hit, "最小の α", round(B[o[0]], 4), flush=True)
