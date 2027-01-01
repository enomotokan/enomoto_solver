"""LP 解と最適解の差の内訳: PYTHONPATH=<highspy> python3 lpgap.py <解の所> <問題>... → lpgap.jsonl に足す。
元の問題の LP (HiGHS、前処理なしの双対。180 秒まで) の最適解 x、双対 y、被約費用 d と、最適解 X で
  cX - cx = Σ_i y_i (a_i X - a_i x) + Σ_j d_j (X_j - x_j)   (最小化に直す。どの項も 0 以上)
なので、隙間が「どの行の余り」「どの列の動き」から来るかを型ごとに足せる (双対は 1 つに決まらないので目安)。
型: 等1 = Σ ±x = 1 の等式 (0-1)、等流 = 右辺 0 の等式、等他、詰 = Σx ≤ 1、覆 = Σx ≥ 1、VB = 2 列で片方が 0-1、大M = 連続/整数と 0-1 が混じる不等式で係数の比 ≥ 10、
順 = 0-1 を 1〜2 個含む差の行 (|係数| 1 の 0-1 でない列が 2 本)、ナ = 0-1 だけの重みつき、他。"""
import json, sys, time, collections, highspy, numpy as np
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; S = Path(sys.argv[1])
def kind(a, b, eq, lo, up):
    n = len(a); nb = int(b.sum()); aa = np.abs(a)
    if eq:
        if nb == n and (aa == aa[0]).all() and abs(up) == aa[0]: return "等1"
        return "等流" if up == 0 else "等他"
    if n == 2 and nb >= 1: return "VB"
    if nb == n:
        if (aa == aa[0]).all():
            r = (up if np.isfinite(up) else -lo) / aa[0]; s = a if np.isfinite(up) else -a; neg = int((s < 0).sum())
            return "詰" if r + neg == 1 else "覆" if r + neg == n - 1 else "個数"
        return "ナ"
    q = aa[~b]
    if 1 <= nb <= 2 and n - nb == 2 and (q == q[0]).all() and a[~b].sum() == 0: return "順"
    if nb and aa[b].max() >= 10 * np.median(q): return "大M"
    return "混" if nb else "連続"
for p in sys.argv[2:]:
    h = highspy.Highs()
    for k, v in dict(output_flag=False, presolve="on", time_limit=170.0, solver="choose", threads=1).items(): h.setOptionValue(k, v)
    h.readModel(str(W / ".miplib_cache" / f"{p}.mps")); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; I = np.array([int(t) == 1 for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    lo, up, c = np.array(lp.col_lower_), np.array(lp.col_upper_), np.array(lp.col_cost_); sg = -1 if lp.sense_ == highspy.ObjSense.kMaximize else 1
    X = np.array([float(v) for v in open(S / f"{p}.txt")]); h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.zeros(n, dtype=np.uint8)); t = time.time(); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: print(p, "LP が解けない", h.getModelStatus(), flush=True); open(D / "lpgap.jsonl", "a").write(json.dumps(dict(p=p, err=str(h.getModelStatus()))) + "\n"); continue
    s = h.getSolution(); x, d, y = np.array(s.col_value), np.array(s.col_dual) * sg, np.array(s.row_dual) * sg
    A = lp.a_matrix_; st, ix, va = np.array(A.start_), np.array(A.index_), np.array(A.value_); cj = np.repeat(np.arange(n), np.diff(st)); o = np.argsort(ix, kind="stable"); ri, rj, rv = ix[o], cj[o], va[o]; rs = np.searchsorted(ri, np.arange(m + 1))
    B = I & (lo >= 0) & (up <= 1); fr = I & (np.abs(x - np.round(x)) > 1e-6); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    aX = np.bincount(ri, rv * X[rj], m); ax = np.bincount(ri, rv * x[rj], m); G = sg * float(c @ X - c @ x); gr = y * (aX - ax); gc = d * (X - x)
    K = [kind(rv[rs[i]:rs[i + 1]], B[rj[rs[i]:rs[i + 1]]], rl[i] == ru[i], rl[i], ru[i]) if rs[i + 1] > rs[i] else "空" for i in range(m)]
    nr, tr, fc, gg = (collections.Counter() for _ in range(4)); tight = (np.abs(ax - rl) < 1e-6 * (1 + np.abs(rl))) | (np.abs(ax - ru) < 1e-6 * (1 + np.abs(ru)))
    for i in range(m):
        nr[K[i]] += 1; gg[K[i]] += gr[i]
        if tight[i]: tr[K[i]] += 1; fc[K[i]] += int(fr[rj[rs[i]:rs[i + 1]]].sum())
    ob = c != 0; co = sg * c * (X - x); T = sorted(co[co > 0], reverse=True); cs = np.cumsum(T) if T else [0]
    q = dict(p=p, m=m, n=n, nb=int(B.sum()), nint=int((I & ~B).sum()), ncont=int((~I).sum()), t=round(time.time() - t, 1), lp=float(c @ x) + lp.offset_, opt=float(c @ X) + lp.offset_, gap=G,
             frac=int(fr.sum()), fracB=int((fr & B).sum()), small=int((fr & B & (x < .1)).sum()), obj=int(ob.sum()), objvals=len(set(np.round(np.abs(c[ob]), 9))), objB=int((ob & B).sum()), objI=int((ob & I & ~B).sum()), objC=int((ob & ~I).sum()),
             up80=int(np.searchsorted(cs, .8 * cs[-1]) + 1) if T else 0, updown=[float(co[co > 0].sum()), float(co[co < 0].sum())], byc={k: float(co[M].sum()) for k, M in (("0-1", B), ("整数", I & ~B), ("連続", ~I))},
             rows=dict(nr), tight=dict(tr), fracin=dict(fc), gr={k: round(float(v), 9) for k, v in gg.items() if abs(v) > 1e-9}, gcol={k: float(gc[M].sum()) for k, M in (("0-1", B), ("整数", I & ~B), ("連続", ~I))},
             nr80=int((np.cumsum(np.sort(gr[gr > 0])[::-1]) < .8 * gr[gr > 0].sum()).sum() + 1) if (gr > 0).any() else 0)
    open(D / "lpgap.jsonl", "a").write(json.dumps(q, ensure_ascii=False) + "\n"); print(p, q["t"], q["lp"], q["opt"], q["gr"], q["gcol"], flush=True)
