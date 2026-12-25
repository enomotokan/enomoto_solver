"""作業表を作る"""
import json
P = {"PACKALNS": 0}; on = {"ENOMOTO_MIP_PACKALNS": "1"}
sets = json.load(open("../symsb_20261224/sets.json"))["p58"]; form = ["30n20b8", "neos-827175", "ns1116954", "s250r10"]
two = lambda p, s, tl, nt: [[p, s, tl, nt, "def", {}], [p, s, tl, nt, "pack", on]]
J = {"path": [j for p in sets + ["supportcase18"] for j in two(p, 1, 60, 1)],  # 道筋の一致 (4 本並べ)
     "main": [j for s in range(1, 9) for j in two("supportcase18", s, 300, 1)] + [j for p in form for s in (1, 2, 3) for j in two(p, s, 300, 1)],
     "bp": [j for q in range(30) for j in two(f"bp{q:02d}", 1, 60, 1) + [[f"bp{q:02d}", 1, 60, 1, "highs", {}]]],
     "t4": [j for p in form + ["supportcase18"] for s in (1, 2, 3) for j in two(p, s, 300, 4)] + [j for q in range(0, 30) for j in two(f"bp{q:02d}", 1, 60, 4)]}
for k, v in J.items(): json.dump(v, open(f"jobs_{k}.json", "w")); print(k, len(v), "最大", sum(j[2] for j in v) / 3600, "時間")
