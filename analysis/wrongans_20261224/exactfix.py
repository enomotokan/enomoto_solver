#!/usr/bin/env python3
"""広い係数の fuzz (scripts/lp_fuzz_wide.py) の種で、HiGHS・当方の解の行の破れを絶対値で出し、整数列をその値に固定した残りの LP を
有理数の単体法で厳密に解く (実行可能か・目的値)。浮動小数の許容に頼らずに、どちらの答えが正しいかを決める道具。
使い方: WIDE_EQ=all python3 exactfix.py 種 [lp|mip]  (要 highspy、PYTHONPATH に python/)"""
import os, sys
from fractions import Fraction as F
import highspy
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import lp_fuzz_wide as fw


def simplex(A, b, c):
    """min c x, A x = b, x >= 0 を有理数で解く (二段階・Bland)。(状態, 値, x)"""
    m, n = len(A), len(c)
    T = []
    for i in range(m):
        s = -1 if b[i] < 0 else 1
        T.append([s * v for v in A[i]] + [F(int(k == i)) for k in range(m)] + [s * b[i]])
    B = [n + i for i in range(m)]

    def run(cost, ncol):
        z = [cost[j] - sum(cost[B[i]] * T[i][j] for i in range(m)) for j in range(n + m)] + [-sum(cost[B[i]] * T[i][-1] for i in range(m))]
        while True:
            e = next((j for j in range(ncol) if z[j] < 0), None)
            if e is None:
                return -z[-1]
            r = min((i for i in range(m) if T[i][e] > 0), key=lambda i: (T[i][-1] / T[i][e], B[i]), default=None)
            if r is None:
                return None
            pv = T[r][e]
            T[r] = [v / pv for v in T[r]]
            for i in range(m):
                if i != r and T[i][e] != 0:
                    f = T[i][e]
                    T[i] = [a - f * q if q else a for a, q in zip(T[i], T[r])]
            f = z[e]
            z[:] = [a - f * q if q else a for a, q in zip(z, T[r])]
            B[r] = e
    v = run([F(0)] * n + [F(1)] * m, n + m)
    if v > 0:
        return "infeasible", v, None
    for i in range(m):  # 0 で残った人工変数を追い出す (追い出せない行は従属なので 0 のまま)
        if B[i] >= n:
            e = next((j for j in range(n) if T[i][j] != 0), None)
            if e is not None:
                pv = T[i][e]; T[i] = [q / pv for q in T[i]]
                for k in range(m):
                    if k != i and T[k][e] != 0:
                        f = T[k][e]; T[k] = [a - f * q for a, q in zip(T[k], T[i])]
                B[i] = e
    v = run(list(c) + [F(0)] * m, n)
    x = [F(0)] * (n + m)
    for i in range(m):
        x[B[i]] = T[i][-1]
    return ("optimal", v, x[:n]) if v is not None else ("unbounded", None, None)


def fixed_lp(p, xi, want_x=False):
    """整数列を xi に固定した LP。厳密な (状態, 目的値)"""
    lo, up, it, c, rows = p
    con = [j for j in range(len(lo)) if not it[j]]
    pos = {j: k for k, j in enumerate(con)}
    nc = len(con)
    base = sum(F(c[j]) * F(xi[j]) for j in range(len(lo)) if it[j]) + sum(F(c[j]) * F(lo[j]) for j in con)
    A, b, ns = [], [], 0
    for r, l, u in rows:
        row, k = [F(0)] * nc, F(0)
        for j, v in r:
            if it[j]: k += F(v) * F(xi[j])
            else: row[pos[j]] += F(v); k += F(v) * F(lo[j])
        if l == u: A.append((row, 0)); b.append(F(l) - k)
        elif l > -fw.inf: A.append((row, -1)); b.append(F(l) - k)
        else: A.append((row, 1)); b.append(F(u) - k)
    for j in con:
        row = [F(0)] * nc; row[pos[j]] = F(1); A.append((row, 1)); b.append(F(up[j]) - F(lo[j]))
    ns = sum(1 for _, s in A if s); M, t = [], 0
    for row, s in A:
        sl = [F(0)] * ns
        if s: sl[t] = F(s); t += 1
        M.append(row + sl)
    st, v, y = simplex(M, b, [F(c[j]) for j in con] + [F(0)] * ns)
    if want_x and st == "optimal":
        return st, float(v + base), [F(xi[j]) if it[j] else F(lo[j]) + y[pos[j]] for j in range(len(lo))]
    return st, float(v + base) if st == "optimal" else float(v or 0)


def absviol(p, x):
    out = []
    for i, (r, l, u) in enumerate(p[4]):
        a = sum(F(v) * F(x[j]) for j, v in r)
        d = max(F(l) - a if l > -fw.inf else F(-1), a - F(u) if u < fw.inf else F(-1))
        if d > F(1, 10**6): out.append((i, "=" if l == u else "不等式", float(d), max(abs(v) for _, v in r)))
    return out


if __name__ == "__main__":
    seed, mip = int(sys.argv[1]), (sys.argv[2:] or ["mip"])[0] == "mip"
    p = fw.gen(seed, mip); it = p[2]
    print("列", len(p[0]), "行", len(p[4]), "整数列", sum(it), "等式", sum(l == u for _, l, u in p[4]))
    sols, cap = {}, []
    viol0 = fw.viol
    fw.viol = lambda p, x, tol: (cap.append(list(x)), viol0(p, x, tol))[1]
    for name, strict in (("HiGHS 既定", False), ("HiGHS 厳しい許容", True)):
        cap.clear(); fw.highs(p, strict)
        if cap: sols[name] = cap[0]
    fw.viol = viol0
    st, z, x = fw.ours(p)
    if x: sols["当方"] = x
    for name, x in sols.items():
        xr = [float(round(v)) if i else v for v, i in zip(x, it)]
        print(f"{name}: 目的値 {sum(a * b for a, b in zip(p[3], xr)):.10g}、整数からのずれの最大 {max([abs(v - round(v)) for v, i in zip(x, it) if i] + [0]):.2e}")
        print("   1e-6 より大きい行の破れ (行, 種類, 絶対値, 最大の係数):", absviol(p, xr) or "なし")
        print("   整数を固定した LP の厳密な答え:", *fixed_lp(p, xr))
