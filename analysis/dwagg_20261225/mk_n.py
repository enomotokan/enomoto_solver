"""組の直しと文字 n の測り直し → jobs_n.json (版 v32、300 秒、既定と 1vhcen を交互。HEAD5 の採る条件: brazil3 の遅れて出る得が残り、nursesched の害が消える)。
先に決め手の 2 問 (×1 は種 1〜3、e も並べる)、次に P58 で働く 10 問の ×1・q1・q2 を 1T・4T、最後に mcsched・dws008-01 と 4T の害。"""
import json
A = {"def": "0", "e": "1vhce", "n": "1vhcen"}; J = []; c = 0
def add(p, s, t, arms=("def", "n")):
    global c
    k = arms if c % 2 == 0 else arms[::-1]; c += 1
    J.extend([p, s, 300, t, a, {"ENOMOTO_MIP_DWBOUND": A[a]}] for a in k)
N = "nursesched-medium-hint03"
for s in (1, 2, 3): add(N, s, 1, ("def", "e", "n")); add("brazil3", s, 1)
for q in ("__q1", "__q2"): add(N + q, 1, 1); add("brazil3" + q, 1, 1)
P = ["noswot", "neos-911970", "rout", "qnet1", "dcmulti", "neos-960392", "binkar10_1", "h80x6320d", "cvs16r128-89", "neos-1456979"]
for q in ("", "__q1", "__q2"):
    for t in (1, 4):
        for p in P: add(p + q, 1, t)
for s in (1, 2, 3): add("brazil3", s, 4)
for q in ("", "__q1", "__q2"): add("mcsched" + q, 1, 1); add("mcsched" + q, 1, 4)
add("dws008-01", 1, 1)
for s in (1, 2, 3): add(N, s, 4)
json.dump(J, open("jobs_n.json", "w"), indent=0); print(len(J))
