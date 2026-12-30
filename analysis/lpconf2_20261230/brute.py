"""作った式を 1 本ずつ確かめる: python3 brute.py <版> <件数> <始めの種> <腕>。前処理・並べ替えを切り、式を全部出させて (LPCUT_DUMP)、
整数の点を総当たりし (連続列は 1 本で、行から区間が決まる)、打ち切り値より良い実行可能な点がどれも式を満たすかを見る。最適値も総当たりと比べる"""
import itertools, json, os, sys, tempfile
ver, N, S0, ARM = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
for k in [k for k in os.environ if k.startswith("ENOMOTO_")]: del os.environ[k]
os.environ.update(ENOMOTO_MIP_NO_PRESOLVE="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_PRELCG="0", ENOMOTO_MIP_ROOTLCG="0", ENOMOTO_MIP_NO_FJ="1", ENOMOTO_MIP_NO_TRIVIAL="1", ENOMOTO_MIP_NO_LP_PROBE="1",
                  ENOMOTO_MIP_NO_ROOT_OBJ_PROBE="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LPCUT=ARM, ENOMOTO_MIP_LPCUT_DUMP="1", ENOMOTO_MIP_REL_GAP="1e-9", OPENBLAS_NUM_THREADS="1")
sys.path.insert(0, ver)
import numpy as np
from enomoto_solver import Model
log = tempfile.TemporaryFile(); keep = os.dup(2); os.dup2(log.fileno(), 2)
bad = rows = ext = skip = opt = 0
for s in range(S0, S0 + N):
    r = np.random.default_rng(s); nb, ng = int(r.integers(5, 10)), int(r.integers(0, 3)); n = nb + ng + 1; K = n - 1
    up = np.r_[np.ones(nb), r.integers(2, 6, ng), float(r.integers(5, 30))]; lo = np.zeros(n)
    if r.random() < .4: lo[nb:K] -= 2; up[nb:K] -= 2
    if r.random() < .4: lo[K] = -float(r.integers(1, 9))
    c = np.r_[r.integers(-9, 12, nb), r.integers(-6, 7, ng), r.integers(-4, 5)].astype(float)
    A, L, U = [], [], []
    for i in range(int(r.integers(4, 12))):
        q = r.random(); a = np.zeros(n); k = r.choice(n if q < .7 else nb, int(r.integers(2, 6)), replace=False); a[k] = r.integers(1, 13, len(k)) * r.choice([-1, 1, 1], len(k))
        if q < .35: a[K] = float(r.choice([-1, 1]))
        x, y = (np.minimum(a * lo, a * up)).sum(), (np.maximum(a * lo, a * up)).sum(); b = float(int(x + (y - x) * r.uniform(.25, .7)))
        A.append(a); L.append(-np.inf if r.random() < .7 else b - 0.0); U.append(b if L[-1] == -np.inf else np.inf)
    A, L, U = map(np.array, (A, L, U))
    X = np.array(list(itertools.product(*[np.arange(lo[j], up[j] + 1) for j in range(K)])))
    B = X @ A[:, :K].T; a = A[:, K]; zl, zu = np.full(len(X), lo[K]), np.full(len(X), up[K]); ok = np.ones(len(X), bool)
    for i in range(len(A)):
        if a[i] == 0: ok &= (B[:, i] >= L[i] - 1e-9) & (B[:, i] <= U[i] + 1e-9)
        else:
            p, q = (L[i] - B[:, i]) / a[i], (U[i] - B[:, i]) / a[i]
            if a[i] < 0: p, q = q, p
            zl, zu = np.maximum(zl, p), np.minimum(zu, q)
    ok &= zl <= zu + 1e-9; X, zl, zu = X[ok], zl[ok], zu[ok]
    F = np.r_[X @ c[:K] + c[K] * zl, X @ c[:K] + c[K] * zu]; best = F.min() if len(F) else None
    m = Model(); v = [m.add_variable(float if j == K else int, float(lo[j]), float(up[j])) for j in range(n)]
    m.set_objective(sum((float(t) * x for t, x in zip(c, v)), 0.0 * v[0]))
    for w, x, y in zip(A, L, U):
        e = sum(float(w[j]) * v[j] for j in np.flatnonzero(w)); m.add_constraint(e <= float(y) if y < np.inf else e >= float(x))
    log.seek(0); log.truncate(); z = m.solve(mip_rel_gap=1e-9, threads=1); log.seek(0)
    if (z.status == "optimal") != (best is not None) or best is not None and abs(z.objective - best) > 1e-5 * (1 + abs(best)):
        bad += 1; print("bad 最適値", s, best, z.status, z.objective, flush=True)
    opt += best is not None
    for l in log.read().decode(errors="replace").splitlines():
        if not l.startswith("LPCUTROW"): continue
        d = json.loads(l[9:])
        if d["n"] != n: skip += 1; continue
        w = np.zeros(n)
        for j, t in d["row"]: w[int(j)] += t
        rows += 1; ext += any(j >= nb for j, _ in d["row"])
        lim = float(d["limit"])
        # 目的が lim より良い部分の連続列の区間で、式の左辺の最大
        l2, u2 = zl.copy(), zu.copy(); f = X @ c[:K]; g = np.ones(len(X), bool)
        if np.isfinite(lim):
            if c[K] == 0: g = f < lim - 1e-6
            elif c[K] > 0: u2 = np.minimum(u2, (lim - 1e-6 - f) / c[K])
            else: l2 = np.maximum(l2, (lim - 1e-6 - f) / c[K])
        g &= l2 <= u2
        act = np.maximum(w[K] * l2, w[K] * u2) + X @ w[:K]
        if g.any() and act[g].max() > d["rhs"] + 1e-6 * (1 + abs(d["rhs"])):
            bad += 1; print("bad 式", s, l, act[g].max(), flush=True)
print(f"終わり 件数 {N} 実行可能 {opt} 式 {rows} (0-1 でない列を含む {ext}) 列の数が違い見なかった {skip} 誤り {bad}")
