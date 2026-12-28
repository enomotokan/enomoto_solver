"""P58 の測り直し (p の漏れを直した版 3a34006154): python3 mkjobs_p2.py 並べ替えの置き場。既定・nrpek × 元・q1・q2、1T・60 秒、種 1。jobs_v<並び>_<台>.json"""
import json, sys
Q = sys.argv[1]; P = json.load(open("../lcggain_20261208/p58.json"))
A = lambda a: (f"{a}_v60", {} if a == "def" else {"ENOMOTO_MIP_NESTHS": a})
O = [["def", "nrpek"], ["nrpek", "def"]]
for q in range(3):
    for w in range(3):
        J = [[p if q == 0 else f"{Q}/{p}__q{q}.mps", "ours", 1, 60, *A(a)] for i, p in enumerate(P) if i % 3 == w for a in O[(i // 3 + q) % 2]]
        json.dump(J, open(f"jobs_v{q}_{w}.json", "w"), indent=0)
