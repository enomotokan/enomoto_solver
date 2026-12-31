"""C (当たる広さ): 元の問題のクリーク・「ちょうど 1 つ」の行の形を数える。python3 cntc.py 並列 > (cntc.jsonl に足す。済んだ問題は飛ばす)
set = 今の chain_move が使う行 (係数 1・上限 1・0-1 列だけ)、clq = 行から出るクリーク (裏返し・係数が違う行も) で set でないもの、eq = 「ちょうど 1 つ」の行"""
import sys, os, json, time, numpy as np
from concurrent.futures import ProcessPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = D + "/../.."
def one(p):
    import highspy
    t = time.time(); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/.miplib_cache/{p}.mps.gz"); h.ensureRowwise(); lp = h.getLp(); a = lp.a_matrix_
    st, ix, v = np.array(a.start_), np.array(a.index_), np.array(a.value_); m, n = lp.num_row_, lp.num_col_
    lo, up, rl, ru = (np.array(z) for z in (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_))
    I = np.array([int(k) == 1 for k in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    b = I & (lo == 0) & (up == 1); row = np.repeat(np.arange(m), np.diff(st)); nz = np.bincount(row, minlength=m)
    allb = np.bincount(row, weights=~b[ix], minlength=m) == 0; one_ = np.bincount(row, weights=v != 1, minlength=m) == 0
    setr = allb & one_ & (ru == 1) & (nz >= 2)
    inset = np.zeros(n, bool); inset[ix[setr[row]]] = True
    newc = np.zeros(n, bool); ncl = 0; eqr = np.zeros(m, bool); covr = np.zeros(m, bool)
    for s, rhs in ((1.0, ru), (-1.0, -rl)):
        c = s * v; bl = b[ix]
        with np.errstate(all="ignore"): lowc = np.where(bl, np.minimum(c, 0), np.where(c > 0, c * lo[ix], c * up[ix]))
        lowc = np.nan_to_num(lowc, nan=0.0, posinf=np.inf, neginf=-np.inf); bb = rhs - np.bincount(row, weights=lowc, minlength=m)
        ok = np.isfinite(bb) & (bb > 1e-4); B = bb[row]; q = bl & ok[row] & (np.abs(c) > B / 2 + 1e-4 * np.maximum(B, 1)); k = np.bincount(row, weights=q, minlength=m)
        good = (k >= 2) & ~setr; ncl += int(good.sum()); newc[ix[q & good[row]]] = True
        # 「ちょうど 1 つ」: 等式・0-1 だけ・どの文字の係数も右辺と同じ
        same = np.bincount(row, weights=np.abs(np.abs(c) - B) > 1e-9, minlength=m) == 0
        if s > 0: eqr = allb & (rl == ru) & ok & same & (nz >= 2)
    neq = np.zeros(n, int); np.add.at(neq, ix[eqr[row]], 1)
    nb = int(b.sum()); g = lambda z: round(float((z & b).sum() / max(nb, 1)), 3)
    return dict(p=p, n=n, m=m, nb=nb, set_rows=int(setr.sum()), set_cols=g(inset), clq_rows=ncl, clq_cols=g(newc), eq_rows=int(eqr.sum()), eq_cols=g(neq > 0), eq2_cols=g(neq == 2), t=round(time.time() - t, 1))
def safe(p):
    try: r = one(p)
    except Exception as e: r = dict(p=p, err=repr(e)[:150])
    open(D + "/cntc.jsonl", "a").write(json.dumps(r) + "\n")
if __name__ == "__main__":
    L = [json.loads(l)["p"] for l in open(R + "/analysis/reform_20261229/4_mtz/all256.jsonl")]
    have = {json.loads(l)["p"] for l in open(D + "/cntc.jsonl")} if os.path.exists(D + "/cntc.jsonl") else set()
    L = sorted((p for p in L if p not in have), key=lambda p: os.path.getsize(f"{R}/.miplib_cache/{p}.mps.gz"))
    with ProcessPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(safe, L))
