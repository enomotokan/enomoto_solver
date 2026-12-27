"""当方と HiGHS が根のノードの後までに固定した 0-1 列の組が、互いに LP で導けるか: python3 implied.py <置き場>
一方の組 (値はどれも 1) だけを元の問題に固定し、もう一方の各列の最小を LP で求める (和の最小が本数と等しければ全部 1 が導ける)"""
import sys, highspy
S = sys.argv[1]; F = str(__import__("pathlib").Path(__file__).resolve().parents[2] / ".miplib_cache/unitcal_7.mps")
def ours(s, n): return {int(t[0]): (float(t[2]), float(t[3])) for t in map(str.split, open(f"{S}/bdo_s{s}.0.{n}")) if t[1] == "1"}
def lpmin(fix, tgt):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(F); L = h.getLp(); n = L.num_col_
    c = [0.0] * n
    for j in tgt: c[j] = 1.0
    lo = list(L.col_lower_); 
    for j in fix: lo[j] = 1.0
    L.col_lower_ = lo; L.col_cost_ = c; L.offset_ = 0.0; L.integrality_ = [highspy.HighsVarType.kContinuous] * n; h.passModel(L); h.run()
    x = h.getSolution().col_value; return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value, [j for j in tgt if x[j] < 1 - 1e-6]
for s in (1, 2):
    a, b = ours(s, "presolve_end"), ours(s, "after_root_node"); O = sorted(j for j in b if b[j][0] >= b[j][1] and a[j][0] < a[j][1])
    H, HR = [], []
    for l in open(f"{S}/bm_s{s}.txt"):
        t = l.split()
        if t[0] != "=" and t[1] == "1" and t[2] == "0": H.append(int(t[0])); HR += [int(t[0])] if t[9] in ("Tsb", "Tnode") else []
    H = sorted(set(H)); HR = sorted(set(HR)); assert all(b[j][0] == 1 for j in O)
    for nm, f, g in (("何も固定しない → HiGHS", [], H), ("当方 → HiGHS の強分枝・ノード分", O, HR), ("当方 → HiGHS 全部", O, H), ("HiGHS → 当方", H, O)):
        st, z, m = lpmin(f, g); print(f"種 {s} {nm}: {st}、{len(g)} 本の和の最小 {z:.4f}、1 と言えない列 (和の最小の解で) {len(m)}")
