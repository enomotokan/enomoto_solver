"""p >= 2 の、説明できない面の式を整数の係数で出す (同じ形は 1 つに)。python3 facets2.py p 件数"""
import sys, itertools, numpy as np, collections
from fractions import Fraction
from scipy.spatial import ConvexHull
from scipy.optimize import linprog
rng = np.random.default_rng(2); p, N = int(sys.argv[1]), int(sys.argv[2]); C = collections.Counter(); ex = {}
for t in range(N):
    a, b = rng.integers(2, 4), rng.integers(2, 5); G = rng.random((a, b)) < rng.uniform(.3, .9)
    V = np.array([v for v in itertools.product((0, 1), repeat=a + b) if sum(v[:a]) == sum(v[a:]) <= p and all(G[i, j] or not (v[i] and v[a + j]) for i in range(a) for j in range(b))], float)
    c = V.mean(0); U, s, W = np.linalg.svd(V - c); r = int((s > 1e-9).sum())
    if r < 2: continue
    H = ConvexHull((V - c) @ W[:r].T); F = {tuple(np.abs(((V - c) @ W[:r].T) @ e[:-1] + e[-1]) < 1e-8) for e in H.equations}
    K = {tuple(V[:, j] == 0) for j in range(a + b)} | {tuple(V[:, j] == 1) for j in range(a + b)} | {tuple(V[:, :a].sum(1) == p)}
    for S in range(1, 1 << a): T = [i for i in range(a) if S >> i & 1]; Nb = [j for j in range(b) if G[T, j].any()]; K.add(tuple(V[:, [a + j for j in Nb]].sum(1) == V[:, T].sum(1)))
    for z in F - K:
        z = np.array(z); k = a + b     # α v <= β、z で等号、ほかで <= β − 1、|α| の和が最小 (等式の分の自由度を疎な形で消す)
        A = np.hstack([V[~z], -V[~z], -np.ones((sum(~z), 1)), np.ones((sum(~z), 1))]); E = np.hstack([V[z], -V[z], -np.ones((sum(z), 1)), np.ones((sum(z), 1))]); q = linprog(np.r_[np.ones(2 * k), .1, .1], A_ub=A, b_ub=-np.ones(sum(~z)), A_eq=E, b_eq=np.zeros(sum(z)))
        w = q.x[:k] - q.x[k:2 * k]; g = q.x[-2] - q.x[-1]; key = (tuple(sorted(np.round(w[:a], 3).tolist())), tuple(sorted(np.round(w[a:], 3).tolist())), round(float(g), 3)); C[key] += 1; ex.setdefault(key, (G.astype(int).tolist(), np.round(w, 2).tolist()))
for k, n in C.most_common(8): print(n, k, ex[k])
