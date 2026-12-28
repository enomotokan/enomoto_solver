"""NESTHS の 3 段目の作業表: python3 mkjobs_c.py 並べ替えの置き場
外側の手間までの枠 (e) と、支度の手間を含めた p の形を測る。種 3 は既定も。irish は b (解が出たら枠を戻す) も。"""
import json, sys
Q = sys.argv[1]
A = lambda a: (f"{a}_t1", {} if a == "def" else {"ENOMOTO_MIP_NESTHS": a})
def g(p, s, arms): return [[p, "ours", s, 600, *A(a)] for a in arms]
def three(p): return g(p, 1, ["ncre", "nrpe"]) + g(p, 2, ["nrpe", "ncre"]) + g(f"{Q}/{p}__q1.mps", 1, ["ncre", "nrpe"]) + g(p, 3, ["nrpe", "def", "ncre"])
c = [three("cmflsp50-24-8-8") + g("germanrr", 1, ["ncre", "nrpe"]),
     three("neos-2746589-doon") + g(f"{Q}/germanrr__q1.mps", 1, ["nrpe", "ncre"]),
     three("irish-electricity") + g("irish-electricity", 2, ["nrpeb"]) + g("irish-electricity", 1, ["ncreb"])]
for i, J in enumerate(c): json.dump(J, open(f"jobs_c{i}.json", "w"), indent=0); print(i, len(J))
