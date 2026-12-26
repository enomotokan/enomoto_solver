"""csched の MPS に、z の差分の行を足し上げた行 Σ_j r_j Σ_{s∈(t−d_j,t]} x_{js} ≤ C を冗長な行として足した版を作る (机上の代わりの実験。コードは変えない)。
足し上げは行 c01_1..c01_t の等式の和: z_t − z_0 = Σ coef·x、z_t ≤ 上限 だけを使う (z の下限 0 は係数がすべて 0 以上なので不要)。
python3 mkagg.py 問題 出力"""
import sys, re, highspy, numpy as np
P, OUT = sys.argv[1:3]; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f".miplib_cache/{P}.mps")
lp = h.getLp(); A = lp.a_matrix_; nm = lp.col_names_; rn = lp.row_names_; ro = {}
for j in range(lp.num_col_):
    for k in range(A.start_[j], A.start_[j + 1]): ro.setdefault(A.index_[k], []).append((j, A.value_[k]))
C = {}
for i, r in ro.items():
    m = re.fullmatch(r"c01_(\d+)", rn[i])
    if m: assert lp.row_lower_[i] == lp.row_upper_[i]; C[int(m[1])] = (r, lp.row_lower_[i])
acc = {}; rhs = 0.0; k = nz = 0; prev = None
for t in sorted(C):
    r, b = C[t]; zs = {nm[j]: a for j, a in r if not nm[j].startswith("x#")}
    if t == min(C): print("初めの行の x 以外の列", zs, b)
    zt = f"z#{t}"; assert zs.get(zt) in (1.0, -1.0), zs; sg = zs[zt]
    others = {c: a for c, a in zs.items() if c != zt}
    if prev is None: free = {c: -a / sg for c, a in others.items()}
    else: assert others == {prev: -sg}, (others, prev)
    prev = zt; rhs += b / sg
    for j, a in r:
        if nm[j].startswith("x#"):
            acc[j] = acc.get(j, 0.0) - a / sg
            if abs(acc[j]) < 1e-9: del acc[j]
    up = lp.col_upper_[nm.index(zt)]; assert all(a > 0 and lp.col_lower_[nm.index(c)] >= 0 for c, a in free.items()), free  # 残る z_0 は下限 0 なので落としてよい
    assert min(acc.values(), default=0) >= 0
    if sum(acc.values()) <= up - rhs + 1e-9: continue
    ix = np.array(sorted(acc), np.int32); h.addRow(-highspy.kHighsInf, up - rhs, len(ix), ix, np.array([acc[j] for j in ix])); 
    h.passRowName(h.getNumRow() - 1, f"agg_{t}"); k += 1; nz += len(ix)
print("足した行", k, "非零", nz, "元", lp.num_row_, len(A.value_)); h.writeModel(OUT)
