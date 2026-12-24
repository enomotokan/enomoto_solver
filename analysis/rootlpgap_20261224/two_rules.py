"""当方の前処理の後の LP に HiGHS の前処理をかけ、規則 15・16 などを切ったときの根の LP の値。python3 two_rules.py 問題 規則+規則,規則,.."""
import json, os, sys, highspy
T = "/tmp/claude-0/s/626640800549/scratchpad"; p = sys.argv[1]; F = f"{T}/i3_{p}.mps" if os.path.exists(f"{T}/i3_{p}.mps") and os.path.getsize(f"{T}/i3_{p}.mps") else f"{T}/i2_{p}.mps"
r = {"problem": p}
for s in sys.argv[2].split(","):
    h = highspy.Highs(); [h.setOptionValue(k, v) for k, v in (("output_flag", False), ("threads", 1), ("time_limit", 120.0))]
    if s != "none": h.setOptionValue("presolve_rule_off", sum(1 << int(b) for b in s.split("+")))
    assert h.readModel(F) != highspy.HighsStatus.kError; h.presolve(); l = h.getPresolvedLp(); l.integrality_ = []
    g = highspy.Highs(); [g.setOptionValue(k, v) for k, v in (("output_flag", False), ("threads", 1), ("time_limit", 120.0))]; g.passModel(l); g.run()
    r[s] = round(g.getInfo().objective_function_value, 6) if g.getModelStatus() == highspy.HighsModelStatus.kOptimal else g.modelStatusToString(g.getModelStatus())
print(json.dumps(r), flush=True)
