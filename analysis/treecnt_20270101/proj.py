"""アフィン包への射影。P π = π − Aᵀ(AAᵀ)⁺A π。固定された列は A と π から落とす (x_j = 定数 は e_j を行空間に足すのと同じ)。
行を長さ 1 にそろえ、(AAᵀ + εI) を 1 回だけ LU 分解し、残りに繰り返し掛ける (行空間の成分は 1 回ごとに ε/(σ²+ε) 倍に縮むので、行が従属でもよい)。"""
import numpy as np, scipy.sparse as sp
from scipy.sparse.linalg import splu
class Proj:
    def __init__(s, A, keep, scale=None, eps=1e-9): # keep = 残す列 (真偽)、scale = 列の縮尺 (x' = scale x。係数は割る)
        s.keep = np.flatnonzero(keep); s.sc = None if scale is None else 1 / scale[s.keep]; A = A.tocsc()[:, s.keep].tocsr()
        if s.sc is not None: A = (A @ sp.diags(s.sc)).tocsr()
        l = np.sqrt(np.asarray(A.multiply(A).sum(axis=1)).ravel()); k = l > 1e-9; A = (sp.diags(1 / l[k]) @ A[k]).tocsr(); s.A = A; s.AT = A.T.tocsr()
        s.lu = splu((A @ s.AT + eps * sp.identity(A.shape[0])).tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True)) if A.shape[0] else None
    def __call__(s, V): # V: 疎な行の並び (式 × 列)。長さ 1 にした射影 (密、列の並びは keep) と、元の長さに対する射影の長さ、残った誤差の最大
        X = np.asarray(V.tocsc()[:, s.keep].todense(), float)
        if s.sc is not None: X = X * s.sc
        l0 = np.linalg.norm(X, axis=1); X = X / np.where(l0 > 1e-12, l0, 1)[:, None]; e = 0.0
        if s.lu is not None:
            for _ in range(4):
                r = s.A @ X.T
                if np.abs(r).max(initial=0) < 1e-12: break
                X = X - (s.AT @ s.lu.solve(r)).T
            e = float(np.abs(s.A @ X.T).max(initial=0))
        l = np.linalg.norm(X, axis=1); l = np.where(l0 > 1e-12, l, 0.0); z = l < 1e-6; return X / np.where(z, 1, l)[:, None] * (~z)[:, None], np.where(z, 0, l), e
