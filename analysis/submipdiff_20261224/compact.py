"""書き出したサブ MIP から固定列 (下限 = 上限) を取り除いた同じ問題を <作業>/dump/<解き手>c/<問題>/<番号>.mps に書く (定数は目的と右辺に移す)。
空になった行は落とす。python3 compact.py <highs|ours>/<問題>/<番号>,..."""
import os, sys
from pathlib import Path
import highspy, numpy as np
from scipy.sparse import csc_matrix
W = Path(os.environ["SUBMIPDIFF_WORK"]) / "dump"
for it in sys.argv[1].split(","):
    h = highspy.Highs(); h.silent(); h.readModel(str(W / f"{it}.mps")); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
    lo, up, c = (np.array(v, float) for v in (lp.col_lower_, lp.col_upper_, lp.col_cost_)); rl, ru = np.array(lp.row_lower_, float), np.array(lp.row_upper_, float)
    A = csc_matrix((np.array(lp.a_matrix_.value_), np.array(lp.a_matrix_.index_), np.array(lp.a_matrix_.start_)), shape=(m, n))
    fx = lo == up; k = np.flatnonzero(~fx); sh = A[:, fx] @ lo[fx]; B = A[:, k].tocsr(); r = np.flatnonzero(np.diff(B.indptr) > 0); e = np.setdiff1d(np.arange(m), r)
    assert np.all(rl[e] - sh[e] <= 1e-6) and np.all(ru[e] - sh[e] >= -1e-6), "空の行が破れている"
    B = B[r].tocsc(); q = highspy.HighsLp(); q.num_col_, q.num_row_ = len(k), len(r); q.col_cost_, q.col_lower_, q.col_upper_ = c[k], lo[k], up[k]
    q.row_lower_, q.row_upper_ = rl[r] - sh[r], ru[r] - sh[r]; q.offset_ = lp.offset_ + float(c[fx] @ lo[fx]); q.sense_ = lp.sense_
    q.a_matrix_.format_ = highspy.MatrixFormat.kColwise; q.a_matrix_.start_, q.a_matrix_.index_, q.a_matrix_.value_ = B.indptr, B.indices, B.data
    ig = lp.integrality_; q.integrality_ = [ig[j] for j in k]
    s, p, i = it.split("/"); f = W / f"{s}c/{p}/{i}.mps"; f.parent.mkdir(parents=True, exist_ok=True); g = highspy.Highs(); g.silent(); g.passModel(q); g.writeModel(str(f))
    print(it, f"列 {n} -> {len(k)}, 行 {m} -> {len(r)}")
