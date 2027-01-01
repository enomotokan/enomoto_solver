"""値の表 (Σ_k z_k = 1、x = Σ_k v_k z_k) の x が、ほかの等式から「d の倍数 + r」しか取れないかを有理数で確かめる: python3 gcd.py 問題 [書き出す MPS]
等式だけを使った合同の伝播: 各整数列に (d, r) (x ≡ r mod d、d = 0 は定数) を持たせ、等式 a x = b - Σ a_j x_j の右辺の合同から x の合同を強める。変わらなくなるまで。0-1 の z を使う表の等式自身は使わない (循環を避ける)。
書き出し: 合わない値の z を 0 に固定した MPS (解は 1 つも失わない)。"""
import math, sys, highspy, numpy as np
from fractions import Fraction as Fr
from pathlib import Path
W = Path(__file__).resolve().parents[3]; p = sys.argv[1]
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(W / ".miplib_cache" / f"{p}.mps")); lp = h.getLp(); A = lp.a_matrix_
st, ix, va = np.array(A.start_), np.array(A.index_), np.array(A.value_); n, m = lp.num_col_, lp.num_row_; R = [[] for _ in range(m)]
for j in range(n):
    for k in range(st[j], st[j + 1]): R[ix[k]].append((j, Fr(float(va[k])).limit_denominator(10**6)))
I = [int(t) == 1 for t in lp.integrality_]; lo, up = list(lp.col_lower_), list(lp.col_upper_); rl, ru = list(lp.row_lower_), list(lp.row_upper_)
B = [I[j] and lo[j] >= 0 and up[j] <= 1 for j in range(n)]; EQ = [i for i in range(m) if rl[i] == ru[i]]
sos = [frozenset(j for j, _ in R[i]) for i in EQ if rl[i] == 1 and len(R[i]) > 2 and all(B[j] and a == 1 for j, a in R[i])]; T = []
for i in EQ:
    x = [(j, a) for j, a in R[i] if not B[j]]; z = [(j, a) for j, a in R[i] if B[j]]
    if len(x) == 1 and I[x[0][0]] and rl[i] == 0 and len(z) > 2 and any(frozenset(j for j, _ in z) <= s and len(s) - len(z) <= 1 for s in sos): T.append((i, x[0], z, next(s for s in sos if frozenset(j for j, _ in z) <= s)))
tb = {t[0] for t in T}; C = {j: (Fr(1), Fr(0)) if I[j] else None for j in range(n)}  # x ≡ r mod d
def g(a, b): return Fr(math.gcd(a.numerator * b.denominator, b.numerator * a.denominator), a.denominator * b.denominator) if a or b else Fr(0)
ch = True; it = 0
while ch and it < 30:
    ch = False; it += 1
    for i in EQ:
        if i in tb or len(R[i]) > 60: continue
        for j, a in R[i]:
            if not I[j]: continue
            d, r = Fr(0), Fr(rl[i]).limit_denominator(10**6)
            for k, b in R[i]:
                if k == j: continue
                if C[k] is None: d = None; break
                d = g(d, b * C[k][0]); r -= b * C[k][1]
            if d is None: continue
            d, r = abs(d / a), r / a; D, r0 = C[j]
            if d == 0 or d.denominator != 1 or r.denominator != 1 or d <= 1 or D % d == 0: continue
            if D == 1 or (d % D == 0): C[j] = (d, r % d); ch = True
fix = []
print(p, "値の表", len(T))
for i, (x, a), z, s in T:
    d, r = C[x]; ok = [(j, -b / a) for j, b in z if (-b / a - r) % d == 0]; bad = [j for j, b in z if (-b / a - r) % d]; fix += bad
    print(f"  {lp.col_names_[x]}: {len(s)} 値、合同 mod {d} 余り {r} → 残る値 {len(ok) + len(s) - len(z)}")
print("0 に固定できる 0-1 列", len(set(fix)))
if len(sys.argv) > 2:
    for j in set(fix): h.changeColBounds(j, 0.0, 0.0)
    h.writeModel(sys.argv[2])
