"""当方の LP の最後の基底 (ENOMOTO_MIP_DEBUG_DUMP_CUT_LP の .bas) の頂点・双対値・ラグランジュの下界を有理数で計算し、当方の点と比べる:
python3 basis_exact.py cutlp.mps cutlp.bas 定数"""
import sys
from fractions import Fraction as F
from cutlp_exact import load
def solve(M, r):
    n = len(M); M = [a[:] + [q] for a, q in zip(M, r)]
    for i in range(n):
        p = next(t for t in range(i, n) if M[t][i] != 0); M[i], M[p] = M[p], M[i]
        v = M[i][i]; M[i] = [a / v for a in M[i]]
        for t in range(n):
            if t != i and M[t][i] != 0:
                f = M[t][i]; M[t] = [a - f * b for a, b in zip(M[t], M[i])]
    return [M[i][n] for i in range(n)]
h, L, R = load(sys.argv[1]); t = open(sys.argv[2]).read().split("\n"); off = F(float(sys.argv[3]))
n, m = L.num_col_, L.num_row_; bas = list(map(int, t[1].split())); xo = [F(float(v)) for v in t[2].split()]
INF = 1e300; c = [F(v) for v in L.col_cost_]
lo = list(L.col_lower_) + list(L.row_lower_); up = list(L.col_upper_) + list(L.row_upper_)
val = xo + [sum(a * xo[j] for j, a in r) for r in R]
A = lambda k, i: (dict(R[i]).get(k, F(0)) if k < n else (F(-1) if k - n == i else F(0)))
fl = float
print("当方の点: 目的値 %.9f" % fl(sum(a * b for a, b in zip(c, xo)) + off))
for k in range(n + m):
    v = max(F(lo[k]) - val[k] if lo[k] > -INF else 0, val[k] - F(up[k]) if up[k] < INF else 0)
    if v > 0: print("  %s%d の破れ %.4e (値 %.6e)" % ("x" if k < n else "r", k if k < n else k - n, fl(v), fl(val[k])))
x = [None] * (n + m)
for k in range(n + m):
    if k in bas: continue
    f = [F(b) for b in (lo[k], up[k]) if abs(b) < INF]
    x[k] = min(f, key=lambda b: abs(b - val[k])) if f else F(0)
xb = solve([[A(k, i) for k in bas] for i in range(m)], [-sum(A(k, i) * x[k] for k in range(n + m) if x[k] is not None) for i in range(m)])
for k, v in zip(bas, xb): x[k] = v
print("基底の厳密な頂点: 目的値 %.9f" % fl(sum(a * b for a, b in zip(c, x)) + off))
for k in range(n + m):
    v = max(F(lo[k]) - x[k] if lo[k] > -INF else 0, x[k] - F(up[k]) if up[k] < INF else 0)
    if v > 0: print("  %s%d の破れ %.4e" % ("x" if k < n else "r", k if k < n else k - n, fl(v)))
    if k in bas and k < n: print("  x%d 厳密 %.17g 当方 %.17g 差 %.3e 費用×差 %.4e" % (k, fl(x[k]), fl(xo[k]), fl(xo[k] - x[k]), fl(c[k] * (xo[k] - x[k]))))
cc = lambda k: c[k] if k < n else F(0)
y = solve([[A(k, i) for i in range(m)] for k in bas], [cc(k) for k in bas])
for k in range(n + m):
    if k in bas: continue
    d = cc(k) - sum(A(k, i) * y[i] for i in range(m)); bad = lo[k] != up[k] and (d < 0 and x[k] == lo[k] or d > 0 and x[k] == up[k])
    print("  非基底 %s%d 被約費用 %.6e 位置 %s%s" % ("x" if k < n else "r", k if k < n else k - n, fl(d), fl(x[k]), " ← 双対実行不能" if bad else ""))
