"""HiGHS の根の間に締まった列の境界のうち、どれが (カットなしの) LP を上げるか: python3 bnd.py <…_0.mps> <…_last.mps> <…_last.src>"""
import sys, highspy, numpy as np
def rd(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(f); return h, h.getLp()
_, a = rd(sys.argv[1]); h, b = rd(sys.argv[2]); src = open(sys.argv[3]).read(); assert a.col_names_ == b.col_names_
b.integrality_ = []; h.passModel(b); inf = highspy.kHighsInf
for i, c in enumerate(src):
    if c != "M": h.changeRowBounds(i, -inf, inf)
val = lambda: (h.run(), h.getObjectiveValue())[1]
full = val(); L0, U0, L1, U1 = map(np.array, (a.col_lower_, a.col_upper_, b.col_lower_, b.col_upper_)); D = [j for j in range(len(L0)) if abs(L0[j] - L1[j]) > 1e-9 or abs(U0[j] - U1[j]) > 1e-9]
for j in D: h.changeColBounds(j, L0[j], U0[j])
base = val(); fx = [j for j in D if L1[j] == U1[j]]; print(f"始めの境界 {base:.1f} 最後の境界 {full:.1f} 変わった列 {len(D)} うち固定 {len(fx)} (1 に {sum(L1[j]>.5 for j in fx)})")
E = []
for j in D:
    h.changeColBounds(j, L1[j], U1[j]); z = val(); h.changeColBounds(j, L0[j], U0[j]); E.append((z - base, j))
cur = base; left = set(D); k = 0
while cur < base + 0.95 * (full - base) and k < 14 and left:
    z, j = max((( h.changeColBounds(j, L1[j], U1[j]), val(), h.changeColBounds(j, L0[j], U0[j]))[1], j) for j in left)
    if z <= cur + 1e-6: print("  これ以上 1 本では上がらない"); break
    h.changeColBounds(j, L1[j], U1[j]); left.discard(j); cur = val(); k += 1; print(f"  {k}: {b.col_names_[j]} 費用 {b.col_cost_[j]:g} [{L0[j]:.4g},{U0[j]:.4g}] -> [{L1[j]:.4g},{U1[j]:.4g}] 界 {cur:.0f}")
