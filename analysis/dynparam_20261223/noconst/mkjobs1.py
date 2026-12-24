"""値をなくす束 B1・B2 の段 1: 外した形を 1 つずつ、その値が当たる問題 5 問ほどで既定と比べる作業表 (jobs1.json)。1T・120 秒・種 3・直列。
問題は数え (sweep_lp/res_lpc2_*・res_swb_t1・res_dc2_FVQq) で当たりの多い、早めに解けるものから選んだ。同じ問題の腕は続けて回す。"""
import json, os
ARMS = {
    "ft": "neos-860300 binkar10_1 mc11 roll3000 h80x6320d", "nit": "mas76 mc11 30n20b8 neos-860300 h80x6320d",
    "topk": "swath1 30n20b8 h80x6320d ns1116954 drayage-25-23",
    "pf0": "ns1116954 neos-827175 physiciansched6-2", "pf1": "ns1116954 qiu 30n20b8 neos-911970 h80x6320d",
    "tau": "physiciansched6-2 qiu 30n20b8 neos-911970 h80x6320d", "flip": "physiciansched6-2 qiu 30n20b8 neos-911970 h80x6320d",
    "xb": "ns1116954 neos-827175 physiciansched6-2", "short": "ns1116954 neos-827175 physiciansched6-2",
    "scale": "drayage-25-23 mik-250-20-75-4 binkar10_1 qiu mc11", "g5": "drayage-25-23 mik-250-20-75-4 binkar10_1 qiu mc11",
    "nbg": "qiu 30n20b8 neos-911970 h80x6320d roll3000",
    "cwork": "eil33-2 neos-860300 swath1 nw04 mc11", "cset": "eil33-2 air03 swath1 qiu rout", "clen": "eil33-2 swath1 qiu rout neos-860300",
    "crow0": "eil33-2 swath1 qiu rout neos-860300", "crow1": "eil33-2 swath1 qiu rout neos-860300",
    "cpp1": "pk1 mas76 mik-250-20-75-4 neos-911970 eil33-2", "cppz": "pk1 mas76 mik-250-20-75-4 neos-911970 roll3000",
    "cpass": "roll3000 mas76 neos-911970 rout qiu", "kfrac": "mas76 eil33-2 neos-911970 roll3000 rout",
    "kmax": "eil33-2 nu25-pr12 swath1", "pool": "neos17 noswot rout qiu neos-911970",
}
byp = {}
for a, ps in ARMS.items():
    # 数えはサブ MIP を除いていることがあり、「効かない」値でも外すと変わりうる (PLUNGE_DEPTH_MAX: 10teams 3 → 50〜185 秒、SWEEP-BRANCH)。
    # 短い 10teams とサブ MIP の多い 2 問はどの腕でも回す (HEAD5)
    for p in dict.fromkeys(ps.split() + ["10teams", "h80x6320d", "neos-860300"]): byp.setdefault(p, []).append(a)
J = []
for p, arms in byp.items():
    J.append([p, "ours", 3, 120, "NC1_def", {}])
    J += [[p, "ours", 3, 120, "NC1_" + a, {"ENOMOTO_MIP_NOCONST": a}] for a in arms]
json.dump(J, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs1.json"), "w")); print(len(J), len(byp))
