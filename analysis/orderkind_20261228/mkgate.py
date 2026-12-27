"""段 2 の関門の作業表 (散らばり 20 問 × ×1・q3・q4 × 既定・s・k、1T・種 1・60 秒)。g は「元のままなら既定、並べ直すなら k」なので流さない。"""
import json
A = [("kg_def", {}), ("kg_s", {"ENOMOTO_MIP_REORDER": "s"}), ("kg_k", {"ENOMOTO_MIP_REORDER": "k"})]; J = []
for i, p in enumerate(json.load(open("problems1.json"))["scat"]):
    for k, v in enumerate(("__q3", "", "__q4")):
        r = (i + k) % 3; J += [[p + v, 1, 60, t, {"THREADS": 1, **e}] for t, e in A[r:] + A[:r]]
json.dump(J, open("jobs_gate_t1.json", "w")); print(len(J))
