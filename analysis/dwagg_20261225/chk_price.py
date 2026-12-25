"""DWBOUND_DUMP の置き場と記録 (stderr) を読み、価格付けの答えを HiGHS と突き合わせる: python3 chk_price.py 置き場 記録"""
import sys, highspy
n = bad = 0
for l in open(sys.argv[2]):
    if not l.startswith("DWPRICE"): continue
    _, i, k, pre, st, z, b, gap = l.rstrip("\n").split("\t"); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("mip_abs_gap", 0.0)
    h.readModel(f"{sys.argv[1]}/p{i}.mps"); h.run(); n += 1; t = h.getInfo().objective_function_value; ms = h.modelStatusToString(h.getModelStatus())
    lb = min(float(b), float(z[5:-1]) if z != "None" else float("inf"))
    if ms == "Optimal" and lb > t + 1e-6 * max(1, abs(t)): bad += 1; print("価格付け", i, "ブロック", k, "前処理", pre, st, "当方", lb, "HiGHS", t)
print("突き合わせ", n, "食い違い", bad)
