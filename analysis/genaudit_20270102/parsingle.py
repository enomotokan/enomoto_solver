"""1 本の行にしか出ない列を除くと平行になる行の組の中身: python3 parsingle.py <pre の場所> <問題 …>。組の中の等式の数、行ごとの単独の列の数・種類・費用"""
import collections, sys
import highspy
for p in sys.argv[2:]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{sys.argv[1]}/{p}.mps"); lp = h.getLp(); a = lp.a_matrix_
    st, ix, va = list(a.start_), list(a.index_), list(a.value_); n, m = lp.num_col_, lp.num_row_; I = [int(t) for t in lp.integrality_] or [0] * n; L, U, C = list(lp.col_lower_), list(lp.col_upper_), list(lp.col_cost_); rl, ru = list(lp.row_lower_), list(lp.row_upper_)
    R = [[] for _ in range(m)]
    for j in range(n):
        for k in range(st[j], st[j + 1]): R[ix[k]].append((j, va[k], st[j + 1] - st[j] == 1))
    g = collections.defaultdict(list)
    for i, r in enumerate(R):
        c = [(j, v) for j, v, s in r if not s]
        if len(c) >= 1: g[tuple((j, round(v / c[0][1], 9)) for j, v in c)].append(i)
    G = [v for v in g.values() if len(v) > 1]; t = collections.Counter(); ex = []
    for v in G:
        e = sum(rl[i] == ru[i] for i in v); s = sorted("".join("IC"[not I[j]] + ("$" if C[j] else "") for j, _, q in R[i] if q) or "-" for i in v); t[(len(v), e, len([1 for j, _, q in R[v[0]] if not q]), tuple(s[:4]))] += 1
    print(p, "m", m, "組", len(G), t.most_common(6))
