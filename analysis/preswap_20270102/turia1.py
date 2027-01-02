"""turia: 元 (a) に「z >= Σ a_k x_k から Σ x_k = 1 の min a_k 倍を引く」だけを施した形 as と、b からそれを戻した形 bn を書く。python3 turia1.py <b の MPS> <出す所>"""
import sys; from pathlib import Path
W = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(W / "analysis/presgap_20270102/tools")); import lib, numpy as np, scipy.sparse as sp
def shift(m, back=False):
    A = m["A"].tocsr(); eq = {}; k = 0; R = []; rl = m["rl"].copy()
    for i in range(A.shape[0]):
        s, e = A.indptr[i:i+2]
        if m["rl"][i] == m["ru"][i] == 1 and (A.data[s:e] == 1).all(): eq[A.indices[s:e].min()] = (i, A.indices[s:e])
    rows, cols, vals = [], [], []
    for i in range(A.shape[0]):
        s, e = A.indptr[i:i+2]; J, v = A.indices[s:e], A.data[s:e]
        if m["ru"][i] < 1e29 or m["rl"][i] <= -1e29 or e - s < 10: continue
        K = J[v < 0]; q = eq.get(K.min()) if len(K) else None
        if q is None or len(set(J) - set(q[1])) != 1: continue
        t = rl[i] if back else -v[v < 0].max() if len(K) == len(q[1]) else 0
        if t == 0: continue
        t = -t if back else t; rl[i] += t; rows += [i]*len(q[1]); cols += list(q[1]); vals += [t]*len(q[1]); k += 1
    B = (A + sp.csr_matrix((vals, (rows, cols)), shape=A.shape)).tocsc(); B.data[abs(B.data) < 1e-9] = 0; B.eliminate_zeros(); return m | dict(A=B, rl=rl), k
for f, n, b in ((W / ".miplib_cache/neos-4413714-turia.mps", "as", False), (sys.argv[1], "bn", True)):
    m, k = shift(lib.read(str(f)), b); print(n, k, lib.stat(m), flush=True); lib.write(m, f"{sys.argv[2]}/turia_{n}.mps")
