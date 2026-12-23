"""4T で p・h・w を 1 つずつ戻す比べの作業表 (HEAD5 の依頼、FKBv)。表 b の 30 問 + mas74、種 1〜3、4 腕。
札: ob4_post (先端、共用)、ob4p_pre (PLSB=gxu)、ob4h_pre (RHDIVE=o)、ob4w_pre (RR2FIX=0)。
種 1 の全問 → 種 2 → 種 3 の順。同じ (問題, 種) の 4 腕を続けて回し、腕の順は組ごとに 1 つずつずらす。"""
import json
P = sorted({x[0] for x in json.load(open("jobs_b.json"))} | {"neos17", "mas74"})
A = [("ob4_post", {}), ("ob4p_pre", {"ENOMOTO_MIP_PLSB": "gxu"}), ("ob4h_pre", {"ENOMOTO_MIP_RHDIVE": "o"}), ("ob4w_pre", {"ENOMOTO_MIP_RR2FIX": "0"})]
J, k = [], 0
for sd in (1, 2, 3):
    for p in P:
        for i in range(4):
            tag, env = A[(i + k) % 4]; J.append([p, "ours", sd, 300, tag, dict(env, THREADS=4)])
        k += 1
json.dump(J, open("jobs_ob4_FKBv.json", "w")); print(len(P), len(J))
