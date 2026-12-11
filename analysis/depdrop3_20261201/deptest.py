"""従属と判定された等式が本当に従属かを確かめる: 自由 MPS (MipProblem::write_mps の形) の等式の行 r を、ほかの等式の一次結合で
表せるか (min ||A^T y - a_r||、lsqr) を見る。python deptest.py 問題.mps 行番号 [行番号 ...]"""
import sys, numpy as np, scipy.sparse as sp
from scipy.sparse.linalg import lsqr
f, targets = sys.argv[1], [int(x) for x in sys.argv[2:]]
kind, rows, cols, sec = {}, {}, {}, None
for l in open(f):
    t = l.split()
    if not t: continue
    if l[0] != ' ' and t[0] in ("NAME", "ROWS", "COLUMNS", "RHS", "RANGES", "BOUNDS", "ENDATA"):
        sec = t[0]; continue
    if sec == "ROWS": kind[t[1]] = t[0]
    elif sec == "COLUMNS":
        if "MARKER" in l: continue
        j = cols.setdefault(t[0], len(cols))
        for k in range(1, len(t) - 1, 2):
            if t[k] != "obj": rows.setdefault(t[k], []).append((j, float(t[k + 1])))
eq = [r for r, k in kind.items() if k == "E" and r in rows]  # 行名は r{i} (write_mps) か R{i} (dump_mps)
idx = {r: i for i, r in enumerate(eq)}
n = len(cols)
def mat(rs):
    I, J, V = [], [], []
    for i, r in enumerate(rs):
        for j, v in rows[r]: I.append(i); J.append(j); V.append(v)
    return sp.csr_matrix((V, (I, J)), shape=(len(rs), n))
print(f"等式 {len(eq)} 本、列 {n}")
for t in targets:
    r = f"r{t}" if f"r{t}" in rows else f"R{t}"
    others = [q for q in eq if q != r]
    A = mat(others)
    a = mat([r]).toarray().ravel()
    y = lsqr(A.T, a, atol=1e-14, btol=1e-14, iter_lim=200000)[0]
    res = A.T @ y - a
    print(f"行 {t}: ||a|| {np.linalg.norm(a):.3e}  残差 {np.linalg.norm(res):.3e} (相対 {np.linalg.norm(res)/np.linalg.norm(a):.3e})  max|y| {np.abs(y).max():.3e}  y の非零 (>1e-9) {int((np.abs(y)>1e-9).sum())}")
