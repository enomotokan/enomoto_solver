"""塊の入口を選ぶ物差しの診断 (答えを使う): pick.py 問題 暫定解の名前... → pick.jsonl
物差しごとに点の高い順に動ける整数列の d 割を選び (同点は無作為)、違う列 D (暫定解と最良解) に入る倍率 = 拾う割合 / d。
blind = D のうち根の LP と暫定解が同じ値の列 (rins が見ない列) だけの倍率。LP は元の問題の根の LP (前処理の前)。
物差し: lpdiff = |LP − 暫定解| / 幅、gain = |被約費用 × (暫定解 − LP)|、rcsmall = −|被約費用|、cost = 暫定解を目的の良い向きへ動かす余地 |c|、
 tight = その列の行のうち暫定解で余裕 0 の行の割合、pool = ほかの走の暫定解と値が違う回数 (前に改善した時に動いた列の代わり。途中の暫定解は残していない)、
 near_lp・near_pool = lpdiff・pool の列から行をたどった近さ (tight 付きは余裕 0 の行だけ)、
 dens = 行ごとの解の密度 (0-1 列は確率 1/2、ほかは一様。係数が小さい整数の行は部分和の DP、ほかは正規近似) の、暫定解の値の割合の行についての最小の低い順。"""
import sys, json, glob, time, numpy as np, scipy.sparse as sp, highspy
from scipy.special import ndtr
R = "/home/user/p20"; p = sys.argv[1]; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/mps/{p}.mps.gz"); lp = h.getLp(); a = lp.a_matrix_
A = (sp.csc_matrix if a.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(lp.num_row_, lp.num_col_)).tocsr(); A.eliminate_zeros(); Ac = A.tocsc()
s = -1 if lp.sense_ == highspy.ObjSense.kMaximize else 1; c = s * np.array(lp.col_cost_); lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
n = len(c); I = np.array([t != highspy.HighsVarType.kContinuous for t in lp.integrality_]) & (up > lo); ii = np.flatnonzero(I); xs = np.loadtxt(f"{R}/sol/{p}.x"); L = np.load(f"{R}/lp/{p}.npz"); z = L["x"]; rng = np.random.default_rng(1)
rc = L["d"]
bins = I & (lo == 0) & (up == 1); wid = np.where(np.isfinite(up - lo), up - lo, 1e6); P = abs(A); P.data[:] = 1.0; Pc = P.tocsc()


def dist(seed, rows):
    """seed の列から (rows の行だけをたどる) 行の数。届かなければ大きい数"""
    B = P[rows]; d = np.full(n, 99.0); d[seed] = 0; f = seed.astype(float); seen = seed.copy()
    for k in range(1, 12):
        f = (B.T @ ((B @ f) > 0).astype(float)) > 0; f &= ~seen
        if not f.any(): break
        d[f] = k; seen |= f; f = f.astype(float)
    return d


def dens(x):
    """min_行 P(x_j = 暫定解の値 | 行) (ほかの列は無作為)。DP の行の数・正規近似の行の数・秒も返す"""
    out = np.ones(n); nd = nn = 0; t0 = time.time(); w = np.minimum(wid, 1e4); mu0 = np.where(np.isfinite(lo), lo, 0) + w / 2; var0 = np.where(I, ((w + 1) ** 2 - 1) / 12, w ** 2 / 12)
    for r in rng.permutation(A.shape[0]):
        if time.time() - t0 > 120: break  # 手間の限り (表に行の数と秒を出す)
        q = slice(A.indptr[r], A.indptr[r + 1]); j = A.indices[q]; v = A.data[q]; b = bins[j]
        if len(j) < 2 or not b.any(): continue
        S = np.abs(v).sum()
        if b.all() and S <= 400 and np.all(v == np.round(v)):
            nd += 1; av = np.abs(v).astype(int); neg = v[v < 0].sum(); lb = max(0, np.ceil(rl[r] - neg - 1e-9)); ub = min(S, np.floor(ru[r] - neg + 1e-9)); T = int(S)
            q0 = np.zeros(T + 1); q0[0] = 1
            for t in av: q0[t:] = (q0[t:] + q0[:-t]) / 2; q0[:t] /= 2
            for t in np.unique(av):  # 1 列を除いた分布
                Q = 2 * q0.copy()
                for k in range(t, T + 1): Q[k] = max(0.0, 2 * q0[k] - Q[k - t])
                C = np.r_[0, np.cumsum(Q)]; F = lambda l, u: max(0.0, C[int(min(u, T)) + 1] - C[int(max(l, 0))]) if u >= max(l, 0) else 0.0
                p0, p1 = F(lb, ub), F(lb - t, ub - t); m = av == t; one = (x[j[m]] > 0.5) == (v[m] > 0); out[j[m]] = np.minimum(out[j[m]], np.where(one, p1, p0) / max(p0 + p1, 1e-300))
        else:
            nn += 1; M = v @ mu0[j]; V = v ** 2 @ var0[j]; jb = j[b]; vb = v[b]; m = M - vb / 2; sd = np.sqrt(np.maximum(V - vb ** 2 / 4, 1e-12)); e = 0.5 * np.abs(v).min() if rl[r] == ru[r] else 1e-9
            F = lambda k: np.maximum(ndtr((ru[r] + e - vb * k - m) / sd) - ndtr((rl[r] - e - vb * k - m) / sd), 1e-300)
            xj = x[jb] > 0.5; out[jb] = np.minimum(out[jb], np.where(xj, F(1), F(0)) / (F(0) + F(1)))
    return out, nd, nn, round(time.time() - t0, 1)


names = sys.argv[2:]; X = {k: np.loadtxt(f"{R}/logs/{k}.x") for k in names}
for nm in names:
    x = X[nm]; D = I & (np.abs(x - xs) > 0.5); df = np.abs(z - x) > 1e-6; bl = D & ~df; act = A @ x; tol = 1e-6 * np.maximum(1, np.abs(act)); tr = (np.abs(act - rl) <= tol) | (np.abs(act - ru) <= tol)
    pool = sum((np.abs(X[k] - x) > 0.5).astype(float) for k in names if k != nm and not np.array_equal(X[k], x)) + np.zeros(n); dd, nd, nn, sec = dens(x)
    sc = dict(lpdiff=np.minimum(np.abs(z - x) / np.minimum(wid, 1e4), 1), cost=np.where(c > 0, x > lo + 0.5, x < up - 0.5) * np.abs(c), tight=(Pc.T @ tr.astype(float)) / np.maximum(np.diff(Ac.indptr), 1), pool=pool, dens=-dd,
              near_lp=-dist(I & df, np.ones(len(tr), bool)), near_lp_tight=-dist(I & df, tr))
    if (pool > 0).any(): sc.update(near_pool=-dist(I & (pool > 0), np.ones(len(tr), bool)), near_pool_tight=-dist(I & (pool > 0), tr))
    sc.update(gain=np.abs(rc * (x - z)), rcsmall=-np.abs(rc))
    o = dict(p=p, inc=nm, nint=len(ii), nD=int(D.sum()), nblind=int(bl.sum()), dens_rows=[nd, nn], dens_secs=sec)
    for d in (0.1, 0.3):
        t = int(np.ceil(d * len(ii)))
        for k, v in sc.items():
            a1 = []; a2 = []
            for _ in range(10):
                o_ = ii[np.lexsort((rng.random(len(ii)), -v[ii]))[:t]]; a1.append(D[o_].sum() / max(D.sum(), 1)); a2.append(bl[o_].sum() / max(bl.sum(), 1))
            o[f"{k}@{d}"] = [round(float(np.mean(a1)) / d, 2), round(float(np.mean(a2)) / d, 2)]
    print(json.dumps(o), flush=True); open(f"{R}/pick.jsonl", "a").write(json.dumps(o) + "\n")
