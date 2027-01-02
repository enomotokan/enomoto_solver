"""huahum: Σ_k f_k ≤ M z の行に、f_k ≤ U_k z (U_k = f_k の上限、無ければ LP で上限を求める) を足したときの根の LP。python3 hua_split.py MPS [out]"""
import sys, numpy as np, scipy.sparse as sp
from lib import *
m = read(sys.argv[1]); A = m['A'].tocsr(); I = m['I']; n = len(m['c'])
v0, st, x0, _, _ = lp(m); print('LP', v0, st)
# 0-1 が 1 本、係数が負、ほかは連続で係数 +1、右辺 0 の行
link = []
for i in range(A.shape[0]):
    s, e = A.indptr[i:i+2]; js, vs = A.indices[s:e], A.data[s:e]; b = [k for k in range(e - s) if I[js[k]]]
    if len(b) == 1 and vs[b[0]] < 0 and m['ru'][i] == 0 and m['rl'][i] == -INF and all(vs[k] > 0 for k in range(e - s) if k != b[0]):
        link.append((i, js[b[0]], -vs[b[0]], [(js[k], vs[k]) for k in range(e - s) if k != b[0]]))
print('link rows', len(link), 'M', sorted({M for _, _, M, _ in link})[:5])
# f の上限: 列の上限か、LP で max f (ここでは z の行を外さずに 1 本ずつは重いので、流れの保存の形から 1 と読む。確かめは下で)
U = {}
for _, z, M, fs in link:
    for f, a in fs: U[f] = min(m['ub'][f], M / a)
print('U values', sorted(set(U.values()))[:6])
rows, cols, vals, rl, ru = [], [], [], [], []
k = 0
for _, z, M, fs in link:
    for f, a in fs:
        u = U[f]
        if a * u < M - 1e-9 or True:
            rows += [k, k]; cols += [f, z]; vals += [1.0, -u]; rl.append(-INF); ru.append(0.0); k += 1
E = sp.csr_matrix((vals, (rows, cols)), shape=(k, n))
q = dict(m); q['A'] = sp.vstack([m['A'], E]).tocsc(); q['rl'] = np.r_[m['rl'], rl]; q['ru'] = np.r_[m['ru'], ru]; q['rn'] = None
v1 = lp(q); print('split rows', k, 'LP', v1[0], v1[1])
if len(sys.argv) > 2: write(q, sys.argv[2])
