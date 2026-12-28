"""前処理の後の MPS を読み、整数の列を親、連続の列を部品に分ける。highspy だけを使う"""
import os, time
import highspy
import numpy as np
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
INF = highspy.kHighsInf


def quiet(**kw):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    for k, v in kw.items(): h.setOptionValue(k, v)
    return h


def read(path, ints=None):
    """固定した列は右辺に移し、空の行を除いて返す (列の型は 0 = 連続、1 = 整数)。ints = 整数の列の名前の集合 (整数の印のない LP のとき)"""
    h = quiet()
    if h.readModel(str(path)) == highspy.HighsStatus.kError: raise RuntimeError(f"読めない: {path}")
    lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; a = lp.a_matrix_
    A = sp.csc_matrix((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(m, n)) if a.format_ == highspy.MatrixFormat.kColwise \
        else sp.csr_matrix((np.array(a.value_), np.array(a.index_), np.array(a.start_)), shape=(m, n)).tocsc()
    lo, up, c = (np.array(v, float) for v in (lp.col_lower_, lp.col_upper_, lp.col_cost_)); rl, ru = np.array(lp.row_lower_, float), np.array(lp.row_upper_, float)
    it = np.array([t != highspy.HighsVarType.kContinuous for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    if ints is not None: it = np.array([v in ints for v in lp.col_names_])
    s = 1.0
    if lp.sense_ == highspy.ObjSense.kMaximize: c, s = -c, -1.0
    fx = up - lo <= 1e-12; act = A[:, fx] @ lo[fx]; off = s * lp.offset_ + c[fx] @ lo[fx]
    A = A[:, ~fx].tocsr(); A.eliminate_zeros(); k = np.diff(A.tocsr().indptr) > 0
    A = A[k]; lo, up, c, it, rl, ru = lo[~fx], up[~fx], c[~fx], it[~fx], (rl - act)[k], (ru - act)[k]
    if q := int(os.environ.get("BD_PERM", 0)):  # 列と行の並べ替え (種)
        g = np.random.default_rng(q); pc, pr = g.permutation(A.shape[1]), g.permutation(A.shape[0]); A = A[pr][:, pc]; lo, up, c, it, rl, ru = lo[pc], up[pc], c[pc], it[pc], rl[pr], ru[pr]
    return dict(A=A.tocsc(), lo=lo, up=up, c=c, rl=rl, ru=ru, int=it, off=off, sense=s)


def int_names(path):
    h = quiet(); h.readModel(str(path)); lp = h.getLp()
    return {v for v, t in zip(lp.col_names_, lp.integrality_) if t != highspy.HighsVarType.kContinuous}


def split(P):
    """連続の列の部品 (行でつながる組)。戻り値: 部品の番号 (連続の列ごと)、部品の数、連続を含む行の部品 (なければ -1)"""
    B = P["A"][:, ~P["int"]].tocsr(); m, n = B.shape
    if n == 0: return np.zeros(0, int), 0, np.full(m, -1)
    G = sp.bmat([[None, B], [B.T, None]]).tocsr() if B.nnz else sp.csr_matrix((m + n, m + n))
    _, l = connected_components(G, directed=False)
    u, cc = np.unique(l[m:], return_inverse=True); mp = {v: i for i, v in enumerate(u)}
    has = np.diff(B.indptr) > 0
    return cc, len(u), np.array([mp[l[i]] if has[i] else -1 for i in range(m)])


def mklp(A, lo, up, c, rl, ru):
    A = A.tocsc(); lp = highspy.HighsLp(); lp.num_col_, lp.num_row_ = A.shape[1], A.shape[0]
    lp.col_cost_, lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_ = c, lo, up, rl, ru
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise; lp.a_matrix_.num_col_, lp.a_matrix_.num_row_ = A.shape[1], A.shape[0]
    lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = A.indptr, A.indices, A.data
    return lp


def run(h):
    t = time.perf_counter(); h.run(); return time.perf_counter() - t
