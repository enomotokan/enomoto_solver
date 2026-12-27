"""元の問題に、根のノードの後までに出た 0-1 列の固定だけを足した式: python3 mkfix.py <置き場>
fd<種> HiGHS が証明の行から直接固定した列だけ / fh<種> HiGHS の組の全部 (根 + 木の最初の分離まで) / fo<種> 当方の組の全部。値はどれも 1"""
import sys, highspy
S = sys.argv[1]; C = str(__import__("pathlib").Path(__file__).resolve().parents[2] / ".miplib_cache") + "/"; sol = [float(x) for x in open(S + "/uc7.sol")]
def ours(s, nm): return {int(t[0]): (float(t[2]), float(t[3])) for t in map(str.split, open(f"{S}/bdo_s{s}.0.{nm}")) if t[1] == "1"}
for s in (1, 2):
    a, b = ours(s, "presolve_end"), ours(s, "after_root_node"); O = {j for j in b if b[j][0] >= b[j][1] and a[j][0] < a[j][1]}; D, H = set(), set()
    for l in open(f"{S}/bm_s{s}.txt"):
        t = l.split()
        if t[0] != "=" and t[1] == "1" and t[2] == "0": H.add(int(t[0])); D |= {int(t[0])} if t[5] == "cutrow" else set()
    for k, X in (("fd", D), ("fh", H), ("fo", O)):
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(C + "unitcal_7.mps")
        for j in X: h.changeColBounds(j, 1.0, 1.0)
        h.writeModel(f"{C}unitcal_7_{k}{s}.mps"); print(k, s, len(X), "最適解と合わない", sum(abs(sol[j] - 1) > 1e-6 for j in X))
