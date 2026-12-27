"""rowsingleton の直しの前 (res_p・res_x の既定) と後 (res_s) の道筋の比べ"""
import json
L = lambda f: [json.loads(l) for l in open(f)]
old = {r["problem"]: r["result"] for r in L("res_p.jsonl") + L("res_x.jsonl") if r["tag"] in ("p_def", "x_def")}
K = ("status", "objective", "bound", "nodes", "root_bound", "root_lp_value", "first_solution_objective"); n = bad = 0
for r in L("res_s.jsonl"):
    a, b = old[r["problem"]], r["result"]; n += 1; d = {k: (a.get(k), b.get(k)) for k in K if a.get(k) != b.get(k)}
    if d: bad += 1; print("違う", r["problem"], d)
print(f"{n} 組のうち違う組 {bad}")
