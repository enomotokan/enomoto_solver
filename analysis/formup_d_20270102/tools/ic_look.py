"""ic97_potential の形: 行 = 2 本の連続 (±1) と 1 本の整数 (係数 T)。PESP の弧として読む。python3 ic_look.py MPS SOL"""
import sys, gzip, numpy as np, collections
from lib import *
m = read(sys.argv[1]); A = m['A'].tocsr(); I = m['I']; n = len(m['c'])
sol = {a[0]: float(a[1]) for a in (l.split() for l in gzip.open(sys.argv[2], 'rt')) if len(a) >= 2 and a[0][0] != '='}
xs = np.array([sol.get(c, 0.0) for c in m['cn']])
print('cont bounds', collections.Counter((m['lb'][j], m['ub'][j]) for j in range(n) if not I[j]).most_common(5))
print('int bounds', collections.Counter((m['lb'][j], m['ub'][j]) for j in range(n) if I[j]).most_common(5))
arcs = collections.defaultdict(lambda: [-INF, INF, None]); Ts = collections.Counter()
for i in range(A.shape[0]):
    s, e = A.indptr[i:i+2]; js, vs = A.indices[s:e], A.data[s:e]
    C = [(j, v) for j, v in zip(js, vs) if not I[j]]; Z = [(j, v) for j, v in zip(js, vs) if I[j]]
    if len(C) != 2 or len(Z) != 1 or sorted(v for _, v in C) != [-1, 1]: print('odd row', i, C, Z); continue
    hd = [j for j, v in C if v == 1][0]; tl = [j for j, v in C if v == -1][0]; z, T = Z[0]; Ts[T] += 1
    a = arcs[(tl, hd, z)]; a[0] = max(a[0], m['rl'][i]); a[1] = min(a[1], m['ru'][i])
print('T', Ts, 'arcs', len(arcs), 'rows', A.shape[0])
print('span', collections.Counter(round(u - l) for l, u, _ in arcs.values()).most_common(10))
print('obj on cont', collections.Counter(m['c'][j] for j in range(n) if not I[j]).most_common(6))
print('obj on int', collections.Counter(m['c'][j] for j in range(n) if I[j]).most_common(6))
z_used = collections.Counter(z for (_, _, z) in arcs); print('int col used by arcs', collections.Counter(z_used.values()))
# 最適解の張力
ten = [xs[h] - xs[t] + 60 * xs[z] for (t, h, z) in arcs]
print('opt obj', m['c'] @ xs + m['off'])
