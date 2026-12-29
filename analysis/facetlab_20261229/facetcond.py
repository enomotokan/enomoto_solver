"""面になる条件の確かめ: 両立のグラフ G (辺 = 両立する入りと出の対、つながっていて孤立点なし) で、x(S) <= y(N(S)) が錐の面 ⇔ G[S∪N(S)] と G[(A\\S)∪(B\\N(S))] がどちらもつながっている (S が全体でない)。python3 facetcond.py 件数"""
import sys, numpy as np
rng = np.random.default_rng(5); bad = n1 = n0 = 0
def conn(G, S, T):
    if not S or not T: return False
    seen = {("a", S[0])}; st = [("a", S[0])]
    while st:
        k, i = st.pop()
        for w in ([("b", j) for j in T if G[i, j]] if k == "a" else [("a", u) for u in S if G[u, i]]):
            if w not in seen: seen.add(w); st.append(w)
    return len(seen) == len(S) + len(T)
for t in range(int(sys.argv[1])):
    a, b = rng.integers(2, 6, 2); G = rng.random((a, b)) < rng.uniform(.25, .9)
    if not conn(G, list(range(a)), list(range(b))): continue
    E = np.array([np.eye(a + b)[i] + np.eye(a + b)[a + j] for i in range(a) for j in range(b) if G[i, j]]); D = np.linalg.matrix_rank(E)   # 錐の次元 = a+b-1
    for m in range(1, (1 << a) - 1):
        S = [i for i in range(a) if m >> i & 1]; N = [j for j in range(b) if G[S, j].any()]; q = E[:, [a + j for j in N]].sum(1) - E[:, S].sum(1); assert (q >= 0).all(); Z = E[q == 0]; face = len(Z) and np.linalg.matrix_rank(Z) == D - 1 and (q > 0).any()
        Ac = [i for i in range(a) if i not in S]; Bc = [j for j in range(b) if j not in N]; c = conn(G, S, N) and ((conn(G, Ac, Bc)) or (len(Bc) == 0 and False) or (len(Ac) == 0 and len(Bc) == 1))
        if len(Bc) == 0 and face: pass
        bad += bool(face) != bool(c) and not (len(Bc) == 0); n1 += bool(face); n0 += 1
print("調べた S", n0, "面", n1, "条件と合わない", bad)
