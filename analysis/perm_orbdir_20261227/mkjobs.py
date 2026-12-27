"""計測の表を作る。同じ (問題, 種) の 2 つの腕を続けて置き、順は組ごとに入れ替える。python3 mkjobs.py"""
import json
def mk(names, seeds, th, tl=60):
    J = []
    for s in seeds:
        for p in names:
            a = [[p, s, tl, "def", {"THREADS": th}], [p, s, tl, "g", {"THREADS": th, "ENOMOTO_MIP_ORBDIR": "g"}]]
            J += a if len(J) // 2 % 2 == 0 else a[::-1]
    return J
B = ["graph20-20-1rand", "misc07", "neos-911970"]; Q = [b + q for b in B for q in ("", "__q1", "__q2")]
json.dump(mk(Q, (1, 2, 3), 1), open("jobs_t1.json", "w"))
json.dump(mk([b + f"__q{k}" for b in B[:2] for k in (3, 4, 5, 6)], (1, 2, 3), 1), open("jobs_t1_more.json", "w"))
json.dump(mk(Q[:6], (1, 2, 3), 4), open("jobs_t4.json", "w"))
# 3 版目: P58 でオービトープが出る 11 問と supportcase18 の ×1・q1・q2 (種 1)。道筋が変わるはずの graph20 と、変わらないはずの misc07 は種 2・3 も
O = "graph20-20-1rand misc07 neos-1456979 neos-827175 neos-911970 neos-960392 neos8 noswot physiciansched6-2 rout sp150x300d supportcase18".split()
json.dump(mk([b + q for b in O for q in ("", "__q1", "__q2")], (1,), 1) + mk(Q[:6], (2, 3), 1), open("jobs_v3_t1.json", "w"))
json.dump(mk(Q[:6], (1, 2, 3), 4), open("jobs_v3_t4.json", "w"))
