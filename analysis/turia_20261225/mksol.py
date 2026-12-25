"""HiGHS を改善解 k 個目で止め、その解を ENOMOTO_MIP_START_FILE の形 (元の列の順に 1 行 1 値) で書く。python3 mksol.py 問題.mps 出力の頭 k..."""
import sys, highspy
for k in map(int, sys.argv[3:]):
    h = highspy.Highs()
    for o, v in (("output_flag", False), ("threads", 1), ("random_seed", 1), ("mip_rel_gap", 0.0), ("mip_max_improving_sols", k), ("time_limit", 120.0)): h.setOptionValue(o, v)
    h.readModel(sys.argv[1]); h.run()
    i = h.getInfo(); x = h.getSolution().col_value; ig = h.getLp().integrality_
    x = [round(v) if ig and ig[j] == highspy.HighsVarType.kInteger else v for j, v in enumerate(x)]
    f = f"{sys.argv[2]}_{k}.txt"; open(f, "w").write("\n".join(repr(float(v)) for v in x))
    print(k, i.objective_function_value, h.modelStatusToString(h.getModelStatus()), f, flush=True)
