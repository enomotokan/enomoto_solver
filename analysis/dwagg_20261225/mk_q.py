"""並べ替えの q1・q2 での割り当て → jobs_q.json (300 秒、種 1、既定と 1hce を交互)。HEAD5 の依頼 2026-12-27。
問題は frac_20261226/permute_mps.py で作る (<名>__q1.mps・<名>__q2.mps)。P58 で働く 10 問は q1・q2 × 1T・4T、brazil3 は q1 の 1T・4T、nursesched は q1 の 1T。"""
import json
P = ["noswot", "neos-911970", "rout", "qnet1", "dcmulti", "neos-960392", "binkar10_1", "h80x6320d", "neos-1456979", "cvs16r128-89"]
A = {"def": {"ENOMOTO_MIP_DWBOUND": "0"}, "e": {"ENOMOTO_MIP_DWBOUND": "1vhce"}}
K = [(f"{p}__q{q}", t) for q in (1, 2) for t in (1, 4) for p in P[:8]]
K += [("nursesched-medium-hint03__q1", 1), ("brazil3__q1", 1), ("brazil3__q1", 4)] + [(f"{p}__q{q}", t) for q in (1, 2) for p in P[8:] for t in (1, 4)]
J = [[p, 1, 300, t, a, A[a]] for i, (p, t) in enumerate(K) for a in (("def", "e") if i % 2 == 0 else ("e", "def"))]
json.dump(J, open("jobs_q.json", "w"), indent=0); print(len(J))
