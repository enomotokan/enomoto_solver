"""P58 の ×1・q1・q2 (1T・60 秒、種 1): python3 mkjobs_p.py 並べ替えの置き場。既定・nrpe (常に効く)・nrpek (n・p は外側に暫定解がない間だけ)。
同じ (問題, 並び) の 3 本は同じ台で続けて、順は回す。jobs_p<並び>_<台>.json"""
import json, sys
Q = sys.argv[1]; P = json.load(open("../lcggain_20261208/p58.json"))
A = lambda a: (f"{a}_p60", {} if a == "def" else {"ENOMOTO_MIP_NESTHS": a})
O = [["def", "nrpe", "nrpek"], ["nrpek", "def", "nrpe"], ["nrpe", "nrpek", "def"]]
for q in range(3):
    for w in range(3):
        J = [[p if q == 0 else f"{Q}/{p}__q{q}.mps", "ours", 1, 60, *A(a)] for i, p in enumerate(P) if i % 3 == w for a in O[(i // 3 + q) % 3]]
        json.dump(J, open(f"jobs_p{q}_{w}.json", "w"), indent=0); print(q, w, len(J))
