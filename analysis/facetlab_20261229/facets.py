"""小さい例の凸包の面を全部求め、x(S) <= y(N(S)) と自明な式だけかを見る (Qhull = scipy、BSD)。python3 facets.py 件数
点: 入り A 本・出 B 本の 0-1、x(A) = y(B) <= 1、両立しない対は同時に 1 にならない。 (p >= 2 なら x(A) = y(B) <= p も)"""
import sys, itertools, numpy as np
from scipy.spatial import ConvexHull
rng = np.random.default_rng(1); N = int(sys.argv[1]); un = tot = 0; ex = []; hist = {}
for t in range(N):
    a, b = rng.integers(2, 5, 2); G = rng.random((a, b)) < rng.uniform(.3, .9); p = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    V = np.array([v for v in itertools.product((0, 1), repeat=a + b) if sum(v[:a]) == sum(v[a:]) <= p and all(G[i, j] or not (v[i] and v[a + j]) for i in range(a) for j in range(b))], float)
    c = V.mean(0); U, s, W = np.linalg.svd(V - c); r = int((s > 1e-9).sum())
    if r < 2: continue
    Q = (V - c) @ W[:r].T; H = ConvexHull(Q); F = {}
    for e in H.equations: z = np.abs(Q @ e[:-1] + e[-1]) < 1e-8; F[tuple(z)] = 1
    # 知られた式: x>=0, y>=0, x(A)<=p, x(S) <= y(N(S)); どれかが同じ点の集まりで等号なら同じ面 (面は最大の等号の集合)
    K = {tuple(V[:, j] == 0): "非負" for j in range(a + b)}; K[tuple(V[:, :a].sum(1) == p)] = "本数"; M = {}
    for S in range(1, 1 << a):
        T = [i for i in range(a) if S >> i & 1]; Nb = [j for j in range(b) if G[T, j].any()]; d = V[:, [a + j for j in Nb]].sum(1) - V[:, T].sum(1); assert (d >= 0).all(); M.setdefault(tuple(d == 0), len(T))
    for z in F:
        tot += 1; k = K.get(z) or (f"S={M[z]}" if z in M else None)
        hist[k] = hist.get(k, 0) + 1
        if k is None:
            un += 1
            if len(ex) < 3: ex.append((G.astype(int).tolist(), V[np.array(z)].astype(int).tolist()[:6]))
print("面", tot, "説明できない面", un, hist); [print(e) for e in ex]
