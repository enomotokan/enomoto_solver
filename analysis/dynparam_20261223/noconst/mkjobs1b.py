"""値ごとの確かめの追い: (1) scale・nbg を 2 つの値に割る (種 3・4)、(2) eil33-2 を 400 秒で (cwork・cset・clen は 120 秒で時間切れだった) → jobs1b.json"""
import json
N = lambda a: {} if a == "def" else {"ENOMOTO_MIP_NOCONST": a}
A = {"def": {}, "scaleS": {"ENOMOTO_T_SIMPLEX_SCALE_MIN_M": "0"}, "scaleR": {"ENOMOTO_T_MIP_ROOTLP_SCALE_MIN_M": "0"},
     "heavy": {"ENOMOTO_T_MIP_NODELP_HEAVY": "0"}, "bgmin": {"ENOMOTO_T_MIP_NODELP_BG_MIN": "1"}}
P = {"10teams": "scaleS scaleR heavy bgmin", "qiu": "scaleS scaleR heavy bgmin", "mc11": "scaleS scaleR", "h80x6320d": "scaleS scaleR heavy bgmin",
     "neos-911970": "heavy bgmin"}
J = [[p, "ours", s, 120, "NC1b_" + a, A[a]] for p, v in P.items() for s in (3, 4) for a in ["def"] + v.split()]
J += [["eil33-2", "ours", 3, 400, "NC1b_" + a, N(a)] for a in ("def", "cwork", "cset", "clen")]
json.dump(J, open("jobs1b.json", "w")); print(len(J))
