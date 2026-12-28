"""dws008-01 に、HiGHS の根が作った 0-1 列だけの短いカットを行として足す: python3 addcov.py 入力.mps 出力.mps a|ab|abc"""
import sys, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); ix = {n: i for i, n in enumerate(h.getLp().col_names_)}; w = sys.argv[3]; inf = highspy.kHighsInf
def ge(P, N, r): J = [ix[f"VAR{k}"] for k in P + N]; h.addRow(r, inf, len(J), J, [1.0] * len(P) + [-1.0] * len(N))
if "a" in w: ge([429, 430, 431], [], 1)
if "b" in w:
    for j, k in ((318, 432), (319, 435), (320, 438), (321, 441)): ge([k, k + 1, k + 2], [j], 0)
if "c" in w: ge([319, 325, 330], [], 1); ge([318, 319, 320, 321, 322], [], 1); ge([318, 324], [], 1); ge([319, 320, 325, 326, 331, 335], [], 1)
h.writeModel(sys.argv[2])
