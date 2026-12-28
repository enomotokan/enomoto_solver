"""⑤ 門 h の 4T の確認の作業表。問題 = orderkind_20261228/problems_conf.json の 29 問、入力 ×1・q5・q6、腕 既定 (g4_def)・h (g4_h)。
対ごとに先後を入れ替える ((問題の番号 + 入力の番号) が偶数なら既定が先)。4T・種 1・300 秒。"""
import json
ps = json.load(open("../orderkind_20261228/problems_conf.json")); A = [("g4_def", {}), ("g4_h", {"ENOMOTO_MIP_REORDER": "h"})]; J = []
for i, p in enumerate(ps):
    for k, v in enumerate(("", "__q5", "__q6")):
        o = A if (i + k) % 2 == 0 else A[::-1]; J += [[p + v, 1, 300, t, {"THREADS": 4, **e}] for t, e in o]
json.dump(J, open("jobs_g4_t4.json", "w")); print(len(ps), len(J), sum(1 for a, b in zip(J[::2], J[1::2]) if a[3] == "g4_def"))
