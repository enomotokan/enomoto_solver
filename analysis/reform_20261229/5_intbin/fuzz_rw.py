"""rw.py の 3 つの腕が解の集合を変えないことを、小さい乱数の問題の総当たりで確かめる: python fuzz_rw.py 件数"""
import itertools, random, sys, numpy as np; from rw import *
bad = strong = 0
for s in range(int(sys.argv[1])):
    g = random.Random(s); n = g.randint(2, 4); lb = [g.randint(-3, 2) for _ in range(n)]; ub = [l + g.choice([1, 2, 3, 4]) for l in lb]
    for j in range(n):
        if g.random() < .45: lb[j], ub[j] = 0, 1
    R = [dict((j, float(g.choice([-5, -3, -2, -1, 1, 2, 3, 4, .5]))) for j in g.sample(range(n), 2 if g.random() < .7 else n)) for _ in range(g.randint(1, 4))]; x0 = [g.randint(l, u) for l, u in zip(lb, ub)]; L, U = [], []
    for r in R:
        v = sum(a * x0[j] for j, a in r.items()); k = g.random(); L.append(-INF if k < .5 else v - g.randint(0, 3)); U.append(INF if .5 <= k < .8 else v + g.randint(0, 3))
    A = np.zeros((len(R), n))
    for i, r in enumerate(R):
        for j, v in r.items(): A[i, j] = v
    st = [0]; ix = []; v = []
    for j in range(n): t = np.nonzero(A[:, j])[0]; ix += list(t); v += list(A[t, j]); st.append(len(ix))
    a = dict(n=n, m=len(R), st=np.array(st), ix=np.array(ix, int), v=np.array(v), integ=np.ones(n, int), lb=np.array(lb, float), ub=np.array(ub, float), c=np.array([float(g.randint(-5, 5)) for _ in range(n)]), rl=np.array(L), ru=np.array(U), off=1.5)
    S = [j for j in pick(a) if g.random() < .8]
    for arm in ("ext", "sub", "str"):
        c, l2, u2, it, Q, L2, U2, off, ns = build(a, arm, S); strong += ns
        for x in itertools.product(*(range(l, u + 1) for l, u in zip(lb, ub))):
            y = list(x) + [0] * (len(c) - n); p = n
            for j in S:
                w = ub[j] - lb[j]
                if x[j] > lb[j]: y[p + x[j] - lb[j] - 1] = 1
                p += w
            ok = all(L[i] <= sum(v * x[j] for j, v in R[i].items()) <= U[i] for i in range(len(R))); ok2 = all(L2[i] <= sum(v * y[j] for j, v in Q[i]) <= U2[i] for i in range(len(Q))); z1 = float(np.dot(a["c"], x)) + 1.5; z2 = float(np.dot(c, y)) + off
            bad += ok != ok2 or abs(z1 - z2) > 1e-9
print("誤り", bad, "強めた行", strong)
