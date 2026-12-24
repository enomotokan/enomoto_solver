"""LP の種について、有理数で厳密な最適値を出す。使い方: exact.py 種 ... (WIDE_EQ は環境変数)
HiGHS の基底 (双対実行可能) から、有理数の双対単体法 (Bland の規則) を回して厳密な最適値を出す"""
import os, sys
from fractions import Fraction as F
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
import highspy, lp_fuzz_wide as W


def solve(A, b):
    n = len(b); M = [r[:] + [v] for r, v in zip(A, b)]
    for k in range(n):
        p = next((i for i in range(k, n) if M[i][k]), None)
        if p is None: return None
        M[k], M[p] = M[p], M[k]
        q = M[k][k]; M[k] = [v / q for v in M[k]]
        for i in range(n):
            if i != k and M[i][k]:
                f = M[i][k]; M[i] = [a - f * c for a, c in zip(M[i], M[k])]
    return [r[n] for r in M]


def check(p, presolve, tol):
    lo, up, it, c, rows = p; n, m = len(lo), len(rows); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("presolve", presolve)
    for o in ("primal_feasibility_tolerance", "dual_feasibility_tolerance"): h.setOptionValue(o, tol)
    for j in range(n): h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
    for r, l, u in rows: h.addRow(max(l, -highspy.kHighsInf), min(u, highspy.kHighsInf), len(r), [j for j, _ in r], [v for _, v in r])
    h.run(); B = h.getBasis(); st = list(B.col_status) + list(B.row_status); K = highspy.HighsBasisStatus
    L = [F(v) for v in lo] + [F(r[1]) if r[1] > -1e300 else None for r in rows]; U = [F(v) for v in up] + [F(r[2]) if r[2] < 1e300 else None for r in rows]
    C = [F(v) for v in c] + [F(0)] * m; bas = [j for j in range(n + m) if st[j] == K.kBasic]
    if len(bas) != m: return None
    x = [None if st[j] == K.kBasic else (U[j] if st[j] == K.kUpper or L[j] is None else L[j]) for j in range(n + m)]
    T = [[F(0)] * (n + m) for _ in range(m)]
    for i, (r, _, _) in enumerate(rows):
        for j, v in r: T[i][j] = F(v)
        T[i][n + i] = F(-1)
    N = n + m; at = {j: ("U" if x[j] == U[j] and x[j] != L[j] else "L") for j in range(N) if j not in bas}
    for it_ in range(500):
        for j in at: x[j] = U[j] if at[j] == "U" else L[j]
        nb = sorted(at)
        # B^-1 を右辺 (rhs) と全非基底列にかける: まとめて掃き出す
        M = [[T[i][j] for j in bas] + [-sum(T[i][j] * x[j] for j in nb)] + [T[i][j] for j in nb] for i in range(m)]
        for k in range(m):
            q = next((i for i in range(k, m) if M[i][k]), None)
            if q is None: return "特異"
            M[k], M[q] = M[q], M[k]; piv = M[k][k]; M[k] = [v / piv for v in M[k]]
            for i in range(m):
                if i != k and M[i][k]:
                    f = M[i][k]; M[i] = [a - f * b for a, b in zip(M[i], M[k])]
        for i, j in enumerate(bas): x[j] = M[i][m]
        d = {j: C[j] - sum(C[bas[i]] * M[i][m + 1 + t] for i in range(m)) for t, j in enumerate(nb)}
        dv = max([F(0)] + [(d[j] if at[j] == "U" else -d[j]) for j in nb if L[j] != U[j]])
        if dv > 0: return f"双対実行可能でない {float(dv)}"
        r = min((i for i in range(m) if (L[bas[i]] is not None and x[bas[i]] < L[bas[i]]) or (U[bas[i]] is not None and x[bas[i]] > U[bas[i]])), key=lambda i: bas[i], default=None)
        if r is None: return float(sum(C[j] * x[j] for j in range(N))), it_, [float(v) for v in x[:n]]
        lowside = L[bas[r]] is not None and x[bas[r]] < L[bas[r]]
        best = None
        for t, j in enumerate(nb):
            a = M[r][m + 1 + t]
            if L[j] == U[j] or a == 0: continue
            # 下に外れた基底を上げる: x_B = .. - a x_j なので、下端の列は a<0、上端の列は a>0 が候補
            s = a if lowside else -a
            if (at[j] == "L" and s < 0) or (at[j] == "U" and s > 0):
                q = abs(d[j] / a)
                if best is None or q < best[0]: best = (q, j)
        if best is None: return "厳密には実行不能"
        o = bas[r]; bas[r] = best[1]; del at[best[1]]; at[o] = "L" if lowside else "U"
    return "回数の上限"


if __name__ == "__main__":
    for s in sys.argv[1:]:
        p = W.gen(int(s), False)
        print("@", s, "当方", W.ours(p)[:2], "| 厳密な最適値 (値, 枢軸の回数)", [r if isinstance(r, str) else r[:2] if r else None for r in (check(p, a, 1e-9) for a in ("off", "on"))], "HiGHS", [W.highs(p, False), W.highs(p, True)])
