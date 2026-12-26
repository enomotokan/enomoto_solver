"""足した行が LP に冗長なことの確かめ: LP の値が元と同じか。python3 chkchain.py 場所 問題…"""
import sys, highspy
for p in sys.argv[2:]:
    v = []
    for f in (f".miplib_cache/{p}.mps", f"{sys.argv[1]}/{p}chain.mps"):
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", 120.0); h.readModel(f)
        for j in range(h.getNumCol()): h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
        h.run(); v.append((h.getNumRow(), h.modelStatusToString(h.getModelStatus()), h.getObjectiveValue()))
    print(p, v, "同じ" if abs(v[0][2] - v[1][2]) <= 1e-6 * max(1, abs(v[0][2])) else "違う", flush=True)
