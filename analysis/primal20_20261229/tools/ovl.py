"""近傍の列の選び方の診断 (答えを使う): ovl.py 問題 暫定解の名前(logs/名前.x) ... → 1 行ずつ JSON を ovl.jsonl に足す
D = 動ける整数列のうち暫定解と最適解の値が違うもの。q = |D| / 動ける整数列。
重なり cap(近傍) = 外した列に入る D の割合 (大きさは動ける整数列の d 割、20 回の平均)、倍率 lift = cap / d (1 = 無作為と同じ)。
近傍は alns_cp.rs の rins (LP との差の列を先に)・graph を写したもの。rins の LP はノードの LP でなく根の LP の点 (元の問題、前処理の前) なので近似。
塊: 違う列 (連続も) を行でつなげた組。組ごとに独立に最適の値へ替えられる。効く塊 = 目的が良くなる塊。min_gain = 効く塊の最小の大きさ (整数列)、
solo = 効く塊のうち、近傍 1 回 (d = 0.5) で丸ごと入る見込み 0.5^大きさ が最大のもの (無作為の近傍)、best_gain = 塊 1 つで縮む残りの割合の最大。"""
import sys, json, numpy as np, scipy.sparse as sp, highspy
from scipy.sparse.csgraph import connected_components
R = "/home/user/p20"; p = sys.argv[1]; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/mps/{p}.mps.gz"); lp = h.getLp(); a = lp.a_matrix_
A = (sp.csc_matrix if a.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(lp.num_row_, lp.num_col_)).tocsr()
c = np.array(lp.col_cost_) * (-1 if lp.sense_ == highspy.ObjSense.kMaximize else 1); lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); n = len(c); Ac = A.tocsc()
I = np.array([t != highspy.HighsVarType.kContinuous for t in lp.integrality_]) & (up > lo); ii = np.flatnonzero(I); xs = np.loadtxt(f"{R}/sol/{p}.x"); rng = np.random.default_rng(1); rlen = np.diff(A.indptr)
try: z = np.load(f"{R}/lp/{p}.npz")["x"]
except Exception: z = None


def graph(t):
    """幅優先 (行と列を交互)。無作為の列から"""
    fr = np.zeros(n, bool); rs = np.zeros(A.shape[0], bool); g = 0
    while g < t:
        s = rng.choice(ii[~fr[ii]]); fr[s] = True; g += 1; Q = np.array([s])
        while len(Q) and g < t:
            r = np.unique(Ac[:, Q].indices); r = r[~rs[r]]; rs[r] = True; q = np.unique(A[r].indices); q = q[~fr[q]]; qi = q[I[q]]; rng.shuffle(qi); qi = qi[: t - g]; fr[qi] = True; g += len(qi); Q = np.r_[qi, q[~I[q]]]; fr[q[~I[q]]] = True
    return fr & I


for nm in sys.argv[2:]:
    x = np.loadtxt(f"{R}/logs/{nm}.x"); dif = np.abs(x - xs) > 1e-6 * np.maximum(1, np.abs(xs)); D = I & (np.abs(x - xs) > 0.5); nD = int(D.sum()); q = nD / len(ii); o = dict(p=p, inc=nm, nint=len(ii), nD=nD, q=round(q, 4), gap=float(c @ (x - xs)))
    if nD:
        for d in (0.1, 0.3, 0.5):
            t = int(np.ceil(d * len(ii))); G = [];
            for _ in range(20 if n < 2e5 else 3): G.append((graph(t) & D).sum() / nD)
            o[f"graph{d}"] = [round(float(np.mean(G)) / d, 2), round(float(np.max(G)), 3)]
            if z is not None: df = I & (np.abs(z - x) > 1e-6); k = int(df.sum()); e = int((df & D).sum()); o[f"rins{d}"] = round((e * min(1, t / max(k, 1)) + (nD - e) * max(0, t - k) / max(len(ii) - k, 1)) / nD / d, 2)
        if z is not None: o["lpdiff"] = [round(k / len(ii), 4), round(e / nD, 3), round(e / max(k, 1), 3)]  # LP との差の列の割合、D のうち入る割合 (再現)、入る列のうち D の割合 (精度)
        cc = np.flatnonzero(dif | D); B = A[:, cc]; B = B[np.diff(B.indptr) > 0]; m = B.shape[0]; _, l = connected_components(sp.bmat([[None, B], [B.T, None]]), directed=False); l = np.unique(l[m:], return_inverse=True)[1]
        sz = np.bincount(l, weights=I[cc].astype(float)); gn = np.bincount(l, weights=c[cc] * (x - xs)[cc]); g = gn > 1e-7 * max(1, abs(c @ x))
        o.update(comps=len(sz), biggest=int(sz.max()), good=int(g.sum()), min_gain=int(sz[g].min()) if g.any() else None, best_gain=round(float(gn.max() / max(o["gap"], 1e-12)), 3), solo=float(0.5 ** sz[g].min()) if g.any() else None)
    print(json.dumps(o), flush=True); open(f"{R}/ovl.jsonl", "a").write(json.dumps(o) + "\n")
