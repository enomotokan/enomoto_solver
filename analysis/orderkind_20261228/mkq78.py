"""q7・q8 の作業表 (門 h の確認の 29 問、腕は既定・h を続けて、先後は入れ替え、1T・種 1・60 秒)。"""
import json
A = [("kc_def", {}), ("kc_h", {"ENOMOTO_MIP_REORDER": "h"})]; J = []
for i, p in enumerate(json.load(open("problems_conf.json"))):
    for k in (7, 8): J += [[f"{p}__q{k}", 1, 60, t, {"THREADS": 1, **e}] for t, e in (A if (i + k) % 2 else A[::-1])]
json.dump(J, open("jobs_q78_t1.json", "w")); print(len(J))
