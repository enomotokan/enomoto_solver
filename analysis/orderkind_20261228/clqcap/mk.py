"""長い順のやり直しの作業表: 5 問、×1 を種 1〜4、q5〜q8 を種 1〜4 で 1 つずつ、腕は既定・l を続けて、先後は入れ替え、300 秒。P58 (×1) は道筋の確かめ用 (60 秒)。"""
import json
P = ["nursesched-sprint-hidden09", "nursesched-sprint02", "nursesched-sprint-late03", "nursesched-medium04", "nursesched-medium-hint03"]
for T in (1, 4):
    A = [(f"cl{T}_def", {}), (f"cl{T}_l", {"ENOMOTO_MIP_CLQEXT_ORDER": "l"})]; J = []; c = 0
    for s in (1, 2, 3, 4):
        for i, p in enumerate(P):
            for n in (p, f"{p}__q{s + 4}"): J += [[n, s, 300, t, {"THREADS": T, **e}] for t, e in (A if c % 2 else A[::-1])]; c += 1
        c += 1
    json.dump(J, open(f"clqcap/jobs_t{T}.json", "w")); print(T, len(J))
P58 = sorted({j[0] for j in json.load(open("../reorder_20261227/jobs_ro_t1.json")) if "__" not in j[0]}); print("P58", len(P58))
json.dump([[p, 1, 60, t, {"THREADS": 1, **e}] for p in P58 for t, e in (("clp_def", {}), ("clp_l", {"ENOMOTO_MIP_CLQEXT_ORDER": "l"}))], open("clqcap/jobs_p58.json", "w"))
