"""門 h の確認の作業表。問題 = selbias_20261228/problems.json (×1 を見ずに q3 だけで選んだ 60 問) のうち P58・組 A に無い物。入力 ×1・q5・q6、腕 既定・s・h を続けて流す。"""
import json
P = json.load(open("problems2.json")); ps = [p for p in json.load(open("../selbias_20261228/problems.json")) if p not in P]
A = [("kc_def", {}), ("kc_s", {"ENOMOTO_MIP_REORDER": "s"}), ("kc_h", {"ENOMOTO_MIP_REORDER": "h"})]; J = []
for i, p in enumerate(ps):
    for k, v in enumerate(("", "__q5", "__q6")):
        r = (i + k) % 3; J += [[p + v, 1, 60, t, {"THREADS": 1, **e}] for t, e in A[r:] + A[:r]]
json.dump(ps, open("problems_conf.json", "w"), indent=0); json.dump(J, open("jobs_conf_t1.json", "w")); print(len(ps), len(J))
