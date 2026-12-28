"""木に入る時点 (列生成がブロックを探す時点) の問題を、列の名前で元の並びに戻して突き合わせる (ordchk.py の続き)。
python3 treecmp.py 問題 札=書き出し[:並び] ... (書き出しは手元の診断 DWDUMP の MPS。並びは元の MPS の列の順を取る問題の名前。最初の札が基準)"""
import sys
from collections import Counter
from pathlib import Path
import numpy as np, highspy
C = Path(__file__).resolve().parents[2] / ".miplib_cache"
def names(p):
    o = []; s = None; seen = set()
    for l in open(C / f"{p}.mps"):
        if l[0] not in " \t\n": s = l.split()[0]; continue
        if s == "COLUMNS" and "'MARKER'" not in l:
            c = l.split()[0]
            if c not in seen: seen.add(c); o.append(c)
    return o
def rows(f, p):
    N = names(p); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); L = h.getLp(); A = L.a_matrix_
    cn, rlo, rup = list(L.col_names_), np.array(L.row_lower_), np.array(L.row_upper_)
    n, m = L.num_col_, L.num_row_; assert n == len(N), (n, len(N))
    st = np.array(A.start_); ix = np.array(A.index_); va = np.array(A.value_); lb = np.array(L.col_lower_); ub = np.array(L.col_upper_); it = np.array([str(t).endswith("kInteger") for t in L.integrality_])
    R = [[] for _ in range(m)]
    if str(A.format_).endswith("kColwise"):
        for j in range(n):
            for k in range(st[j], st[j + 1]): R[ix[k]].append((N[int(cn[j][1:])], va[k], j))
    else:
        for i in range(m):
            for k in range(st[i], st[i + 1]): R[i].append((N[int(cn[ix[k]][1:])], va[k], ix[k]))
    out = Counter()
    for i, r in enumerate(R):
        sh = sum(a * lb[j] for _, a, j in r if lb[j] == ub[j]); q = [(c, a, j) for c, a, j in r if lb[j] != ub[j]]
        if not q: continue
        lo, up = rlo[i] - sh, rup[i] - sh
        b = all(it[j] and lb[j] >= 0 and ub[j] <= 1 for *_, j in q); one = len({a for _, a, _ in q}) == 1 and abs(q[0][1]) == 1; v = up if np.isfinite(up) else lo
        k = "1列" if len(q) == 1 else ("集合" if b and one and abs(abs(v) - 1) < 1e-9 else "個数" if b and one else "2値の整数係数" if b and all(a == round(a) for _, a, _ in q) else "ほか") + ("=" if lo == up else "")
        out[(k, tuple(sorted((c, round(float(a), 9)) for c, a, _ in q)), round(float(lo), 9), round(float(up), 9))] += 1
    b = {N[int(cn[j][1:])]: (float(lb[j]), float(ub[j])) for j in range(n)}
    return out, b
if __name__ == "__main__":
    p = sys.argv[1]; base = None
    for a in sys.argv[2:]:
        t, f = a.split("=", 1); f, _, o = f.partition(":"); r, b = rows(f, o or p); K = Counter(); 
        for k, c in r.items(): K[k[0]] += c
        print(f"{p} {t}: 固定 {sum(l == u for l, u in b.values())} 行 {sum(K.values())}", dict(sorted(K.items())), end=" ")
        if base:
            d1, d2 = base[0] - r, r - base[0]; D = Counter(); E = Counter()
            for k, c in d1.items(): D[k[0]] += c
            for k, c in d2.items(): E[k[0]] += c
            print("| 境界の違う列", sum(b[c] != base[1][c] for c in b), "| 基準だけの行", dict(D), "| こちらだけの行", dict(E), end="")
        else: base = (r, b)
        print(flush=True)
