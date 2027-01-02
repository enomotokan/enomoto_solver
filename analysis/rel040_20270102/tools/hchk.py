"""既知の値がない問題を HiGHS 1.16.1 で解いて、計測の走と 1e-6 (相対) で比べる: hchk.py <MPS> <組,組> <秒>"""
import json, sys, highspy; from pathlib import Path
f, sets, tl = sys.argv[1], sys.argv[2].split(","), float(sys.argv[3]); p = Path(f).stem; h = highspy.Highs()
for k, v in (("output_flag", False), ("threads", 1), ("mip_rel_gap", 0.0), ("time_limit", tl)): h.setOptionValue(k, v)
h.readModel(f); h.run(); z = h.getInfo().objective_function_value; st = h.modelStatusToString(h.getModelStatus())
W = [r for r in map(json.loads, open("/home/user/rel040/runs.jsonl")) if r["problem"] == p and r["set"] in sets]; O = [r for r in W if r["status"] == "optimal"]; e = 1e-6 * max(1, abs(z))
print(p, "HiGHS", st, z, "| 走", len(W), "最適", len(O), "食い違い", sum(abs(r["obj"] - z) > e for r in O) if st == "Optimal" else "-", "値", sorted({r["obj"] for r in O})[:1], sorted({r["obj"] for r in O})[-1:], flush=True)
