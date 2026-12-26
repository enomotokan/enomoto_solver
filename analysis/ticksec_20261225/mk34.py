"""csdl で遅くなった (か両方の種で同じ向きに動いた) 問題を種 3・4 で測り直す一覧 (偶然と枠のずれの切り分け)"""
import json
P = ["neos-1456979", "neos5", "neos-911970", "mc11", "qiu", "timtab1", "noswot", "neos17"]
J = []
for s in (3, 4):
    for i, p in enumerate(P):
        a = [[p, "ours", s, 300, "def_t1x300", {"ENOMOTO_MIP_TKSCAN": "2", "THREADS": 1}],
             [p, "ours", s, 300, "csdl_t1x300", {"ENOMOTO_MIP_TKSCAN": "2", "ENOMOTO_MIP_TICKFILL": "csdl", "THREADS": 1}]]
        J += a if (i + s) % 2 else a[::-1]
json.dump(J, open("jobs_l_s34.json", "w")); print(len(J))
