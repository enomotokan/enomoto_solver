"""COPT の前処理が列を半分以下にした問題で、何が消せるかの確かめ: python3 why.py (highspy は読み込みだけ)
kakapo: 3 列の行 a s_i - a s_j + M b >= r の 0-1 列 b を、同じ開始時刻の対 {i, j} でまとめる。b の 2 つの値が「差 > 0」「差 < 0」に分かれるなら、同じ対の b は全部同じ値 (または逆) になり 1 本でよい。
satellites2: 0-1 だけの等式 (流れの保存) の入り・出の本数。"""
import collections, sys, highspy, numpy as np
from pathlib import Path
W = Path(__file__).resolve().parents[3]
def load(p):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(W / ".miplib_cache" / f"{p}.mps")); lp = h.getLp(); A = lp.a_matrix_
    st, ix, va = np.array(A.start_), np.array(A.index_), np.array(A.value_); R = [[] for _ in range(lp.num_row_)]
    for j in range(lp.num_col_):
        for k in range(st[j], st[j + 1]): R[ix[k]].append((j, float(va[k])))
    I = [int(t) == 1 for t in lp.integrality_]; lo, up = list(lp.col_lower_), list(lp.col_upper_)
    return R, list(lp.row_lower_), list(lp.row_upper_), [I[j] and lo[j] == 0 and up[j] == 1 for j in range(lp.num_col_)], list(lp.col_cost_), lo, up
R, rl, ru, B, c, lo, up = load("neos-5107597-kakapo")
W1 = collections.defaultdict(lambda: [-1e30, 1e30, -1e30, 1e30])  # (b, i, j) → b = 0 / 1 の時の s_i - s_j の範囲
for r, a, z in zip(R, rl, ru):
    if len(r) != 3 or sum(B[j] for j, _ in r) != 1: continue
    b = next(x for x in r if B[x[0]]); (i, ai), (j, aj) = sorted(x for x in r if not B[x[0]])
    if ai + aj: continue
    for v in (0, 1):
        L, U = (a - b[1] * v) / ai, (z - b[1] * v) / ai
        if ai < 0: L, U = U, L
        q = W1[b[0], i, j]; q[2 * v] = max(q[2 * v], L); q[2 * v + 1] = min(q[2 * v + 1], U)
P = collections.defaultdict(list); bad = 0
for (b, i, j), (l0, u0, l1, u1) in W1.items():
    if l0 > 0 and u1 < 0: P[i, j].append((b, 0))
    elif l1 > 0 and u0 < 0: P[i, j].append((b, 1))
    else: bad += 1
print("kakapo: 順序の 0-1 列", len({k[0] for k in W1}), "(b, 対) の組", len(W1), "符号に分かれない組", bad, "/ 対", len(P), "対ごとの本数", collections.Counter(map(len, P.values())))
par = {}
def f(x):
    while par.setdefault(x, x) != x: x = par[x]
    return x
for v in P.values():
    for b, _ in v[1:]: par[f(b)] = f(v[0][0])
print("  同じ対の b をまとめると", len({f(b) for v in P.values() for b, _ in v}), "本")
R, rl, ru, B, c, lo, up = load("satellites2-60-fs")
K = collections.Counter(); E = []
for r, a, z in zip(R, rl, ru):
    if a == z == 0 and all(B[j] for j, _ in r) and all(abs(v) == 1 for _, v in r): K[tuple(sorted((sum(v > 0 for _, v in r), sum(v < 0 for _, v in r))))] += 1; E.append(r)
print("satellites2-60-fs: 0-1 の流れの等式", len(E), "(少ない側, 多い側) の本数", K.most_common(8))
