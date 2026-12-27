"""固定された 0-1 列を 1 本ずつ 0 に置いた LP (カットなし、元の問題) の値: python3 lpprobe.py <置き場>
打ち切り値を超える・実行不能なら、その列の固定は「その列を LP で試す」だけで得られる"""
import sys, collections, highspy
S = sys.argv[1]; F = str(__import__("pathlib").Path(__file__).resolve().parents[2] / ".miplib_cache/unitcal_7.mps"); CUT = 19635577.88
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(F); n = h.getNumCol()
for j in range(n): h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
h.run(); z0 = h.getInfo().objective_function_value; x0 = list(h.getSolution().col_value); print(f"根の LP {z0:.1f}、打ち切り値までの残り {CUT - z0:.0f}")
def probe(j):
    h.changeColBounds(j, 0.0, 0.0); h.run(); st = h.modelStatusToString(h.getModelStatus()); z = h.getInfo().objective_function_value; h.changeColBounds(j, 0.0, 1.0)
    return ("実行不能" if "nfeasible" in st else "打ち切り超え" if z > CUT else "残る"), z
def ours(s, nm): return {int(t[0]): (float(t[2]), float(t[3])) for t in map(str.split, open(f"{S}/bdo_s{s}.0.{nm}")) if t[1] == "1"}
for s in (1, 2):
    a, b = ours(s, "presolve_end"), ours(s, "after_root_node"); O = [j for j in b if b[j][0] >= b[j][1] and a[j][0] < a[j][1]]; H = {}; first = []
    for l in open(f"{S}/bm_s{s}.txt"):
        t = l.split()
        if t[0] != "=" and t[1] == "1" and t[2] == "0" and t[9] in ("Tsb", "Tnode") and int(t[0]) not in H: H[int(t[0])] = t[5]; first += [int(t[0])] if t[5] == "cutrow" else []
    for nm, X in (("HiGHS の強分枝・ノード分", list(H)), ("当方", O)):
        R = {j: probe(j) for j in X}; print(f"種 {s} {nm} {len(X)} 本:", dict(collections.Counter(v[0] for v in R.values())))
        if nm[0] == "H": print("   HiGHS で証明の行から直接固定された列:", [(j, R[j][0], round(R[j][1] - z0) if R[j][0] != "実行不能" else None, "根の LP の値", round(x0[j], 3)) for j in first])
