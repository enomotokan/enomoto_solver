"""束の判定: P58 1T 120 秒、def・b1・b2 を同じ (問題, 種) で続けて。種 3 → jobs2.json (45 本ずつの jobs2_<k>.json にも分ける)。
種 4 は FVQq の台で回す (jobs2_s4.json、HEAD5 の割り振り)"""
import json, sys
P = list(dict.fromkeys(j[0] for j in json.load(open("../jobs_b5_p58.json")))); assert len(P) == 58
arms = {"def": {}, "b1": {"ENOMOTO_MIP_NOCONST": "b1"}, "b2": {"ENOMOTO_MIP_NOCONST": "b2"}}
mk = lambda s: [[p, "ours", s, 120, "NC2_" + a, e] for p in P for a, e in arms.items()]
J = mk(3); json.dump(mk(4), open("jobs2_s4.json", "w"))
json.dump(J, open("jobs2.json", "w"))
for k in range(0, len(J), 45): json.dump(J[k:k + 45], open(f"jobs2_{k // 45}.json", "w"))
print(len(J), (len(J) + 44) // 45)
