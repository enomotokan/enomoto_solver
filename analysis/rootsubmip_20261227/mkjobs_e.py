"""14 問の 2 本目以降: python3 mkjobs_e.py 並べ替えの置き場。1 走で差の出た csched008・dws008-01・csched007 の種 2 と q1 (種 1) × 既定・ncre・nrpe。
2 時間の上限で切れた app1-2 の nrpe と ns1952667 の ncre は jobs_d0・d1 の再開で回す。"""
import json, sys
Q = sys.argv[1]
A = lambda a: (f"{a}_t1", {} if a == "def" else {"ENOMOTO_MIP_NESTHS": a})
g = lambda p, s, o: [[p, "ours", s, 600, *A(a)] for a in o]
for i, p in enumerate(["csched008", "dws008-01", "csched007"]):
    J = g(p, 2, ["nrpe", "ncre", "def"]) + g(f"{Q}/{p}__q1.mps", 1, ["ncre", "def", "nrpe"])
    json.dump(J, open(f"jobs_e{i}.json", "w"), indent=0)
