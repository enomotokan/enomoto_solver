"""⑦ 悪くなった 5 対の種 2・3 (HEAD5 の指示)。既定 (g4b_def) と h (g4b_h)、4T・300 秒、対ごとに先後を入れ替え。"""
import json
P = ["n2seq36q__q5", "nursesched-sprint-hidden09__q5", "nursesched-sprint-hidden09__q6", "neos-633273__q6", "ns1208400__q5"]
A = [("g4b_def", {}), ("g4b_h", {"ENOMOTO_MIP_REORDER": "h"})]; J = []; k = 0
for s in (2, 3):
    for p in P:
        o = A if k % 2 == 0 else A[::-1]; k += 1; J += [[p, s, 300, t, {"THREADS": 4, **e}] for t, e in o]
json.dump(J, open("jobs_g4b_t4.json", "w")); print(len(J))
