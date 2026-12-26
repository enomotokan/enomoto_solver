"""VI が根で固定した 0-1 列の正しさの確かめ: 固定と反対の値に置いた問題が不能か (HiGHS 60 秒)。python3 vi_check.py 置き場所 vi.so 問題 個数。固定の後の問題を <問題>.vi.mps に書く"""
import os, random, sys
os.environ["VI_ROOT"] = "1"; os.environ["VI_NOCUT"] = "1"
D, SO, P, K = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]); sys.argv = ["vi.py", D, SO, "0"]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vi.py")).read(); G = {"__file__": os.path.abspath(__file__), "__name__": "x"}
src = src.replace('    R["cuts_solution"] = cutsol\n', '    R["cuts_solution"] = cutsol; globals()["GOT"] = (L, U, RT, I); return R\n').replace('"time_limit", 60.0)', '"time_limit", 1.0)', 1); exec(compile(src, "vi.py", "exec"), G); print(G["one"](P))
import highspy, numpy as np
L, U, RT, I = G["GOT"]; a, b = RT["clq"]; f = np.flatnonzero((I == 1) & (L == 0) & (U == 1) & (a == b)); print("固定", len(f)); random.Random(3).shuffle(f); r = {}
for j in f[:K]:
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 60.0); h.readModel(f"{D}/{P}.pre3.mps"); h.changeColCost(int(j), 0.0); v = 1 - a[j]; h.changeColBounds(int(j), v, v); h.run(); s = str(h.getModelStatus()).split(".")[-1] + ("/解あり" if h.getInfo().primal_solution_status == 2 else ""); r[s] = r.get(s, 0) + 1
print(r)
for nm, (x, y) in (("base", (L, U)), ("vi", (a, b))):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{D}/{P}.pre3.mps")
    for j in np.flatnonzero((x > -1e20) | (y < 1e20)): h.changeColBounds(int(j), x[j] if x[j] > -1e20 else -highspy.kHighsInf, y[j] if y[j] < 1e20 else highspy.kHighsInf)
    h.writeModel(f"{D}/{P}.{nm}.mps")
