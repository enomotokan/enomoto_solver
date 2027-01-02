"""根のカットを足した LP を有理数で解き、カットの右辺を動かしたときの最適値を出す: python3 cutlp_exact.py cutlp.mps 定数"""
import sys, os
from fractions import Fraction as F
import highspy
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); L = h.getLp(); A = L.a_matrix_
    R = [[] for _ in range(L.num_row_)]
    for j in range(L.num_col_):
        for k in range(A.start_[j], A.start_[j+1]): R[A.index_[k]].append((j, F(A.value_[k])))
    return h, L, R
def vertex(h, L, R, rl, ru):
    """HiGHS の最後の基底の有理数の頂点・双対値・目的値"""
    n, m = L.num_col_, L.num_row_; b = h.getBasis(); B = highspy.HighsBasisStatus
    lo = [L.col_lower_[j] for j in range(n)]; up = [L.col_upper_[j] for j in range(n)]
    x = [None]*(n+m); bas = []
    for k, s in enumerate(list(b.col_status)+list(b.row_status)):
        l, u = (lo[k], up[k]) if k < n else (rl[k-n], ru[k-n])
        if s == B.kBasic: bas.append(k)
        else: x[k] = F(0) if s == B.kZero else (F(l) if s == B.kLower else F(u))
    col = {k: [F(0)]*m for k in range(n+m)}
    for i, r in enumerate(R):
        for j, v in r: col[j][i] = v
        col[n+i][i] = F(-1)
    rhs = [-sum(col[k][i]*x[k] for k in range(n+m) if x[k] is not None) for i in range(m)]
    c = [F(L.col_cost_[k]) if k < n else F(0) for k in range(n+m)]
    def solve(M, r):
        M = [a[:]+[q] for a, q in zip(M, r)]
        for i in range(m):
            p = next(t for t in range(i, m) if M[t][i] != 0); M[i], M[p] = M[p], M[i]
            pv = M[i][i]; M[i] = [v/pv for v in M[i]]
            for t in range(m):
                if t != i and M[t][i] != 0: f = M[t][i]; M[t] = [a-f*b_ for a, b_ in zip(M[t], M[i])]
        return [M[i][m] for i in range(m)]
    xb = solve([[col[k][i] for k in bas] for i in range(m)], rhs)
    for k, v in zip(bas, xb): x[k] = v
    y = solve([col[k][:] for k in bas], [c[k] for k in bas])
    z = sum(c[k]*x[k] for k in range(n+m)) + F(L.offset_)
    bad = 0.0
    for k in range(n+m):
        l, u = (lo[k], up[k]) if k < n else (rl[k-n], ru[k-n])
        bad = max(bad, float(F(l)-x[k]) if l > -1e300 else 0, float(x[k]-F(u)) if u < 1e300 else 0)
        d = c[k]-sum(a*b_ for a, b_ in zip(col[k], y))
        if x[k] is not None and k not in bas and l != u:
            if (d < 0 and x[k] == l) or (d > 0 and x[k] == u): bad = max(bad, 1e9)
    return z, y, bad
if __name__ == "__main__":
    off = float(sys.argv[2])
    for d in (0.0, 1e-12, 1e-11, 3.5541e-11, 4e-11, 1e-10, 1e-9):
        h, L, R = load(sys.argv[1]); i = 10
        ru = list(L.row_upper_); rl = list(L.row_lower_); ru[i] += d
        h.changeRowBounds(i, rl[i], ru[i])
        for o in ("primal_feasibility_tolerance", "dual_feasibility_tolerance"): h.setOptionValue(o, 1e-10)
        h.run(); z, y, bad = vertex(h, L, R, rl, ru)
        print("緩め %.1e (実際 %.3e) 厳密な頂点の値 %.6f カットの双対値 %.3e 頂点の破れ %.1e" % (d, float(F(ru[i])-F(L.row_upper_[i])), float(z)+off, float(y[i]), bad))
