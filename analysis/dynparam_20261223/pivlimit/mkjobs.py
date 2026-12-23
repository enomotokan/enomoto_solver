#!/usr/bin/env python3
"""LP の候補 5 (PIVOT_SEARCH_LIMIT) の作業表: 10 問 × 種 1〜3 × 上限 8・16・64 (64 は既定)。腕の順は問題と種で回す。python3 mkjobs.py → jobs_s<種>.json"""
import json
P = ["10teams", "neos17", "cvs16r128-89",  # LP の時間のうち通常の分解が 1 割を超える 3 問
     "30n20b8", "mzzv42z", "physiciansched6-2", "ns1116954", "qiu", "mc11",  # 64 列で止まる回が多い (21〜55%)
     "neos-911970"]  # 分解の割合が次に大きい (5.4%)。64 では止まらない
L = [("l8", 8), ("l16", 16), ("def", 64)]
for s in (1, 2, 3):
    J = []
    for i, p in enumerate(P):
        for t in range(3):
            a, v = L[(i + s + t) % 3]
            J.append([p, "ours", s, 300, "LP5_" + a, {"ENOMOTO_PIVOT_SEARCH_LIMIT": str(v), "ENOMOTO_MIP_DYNCOUNT": "lp"}])
    json.dump(J, open(f"jobs_s{s}.json", "w"), indent=0)
