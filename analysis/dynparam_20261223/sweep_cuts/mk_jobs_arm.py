"""候補 1・2 の天井の比べ (../ceil_cuts.md) の作業表 jobs_arm_s<種>.json を作る。
腕: def (既定、両方で共用)、pl3・pl12 = ENOMOTO_T_MIP_PATH_AGG_MAX_LEN 3・12 (既定 6)、ml25・ml100 = ENOMOTO_T_MIP_NODE_CUT_MAXLEN_MIN 25・100 (既定 50)。
同じ (問題, 種) の全腕を続けて置き、腕の順は (問題の番号 + 種) で回す。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
A = "mc11 exp-1-500-5-5 timtab1 h80x6320d neos17 swath1 mik-250-20-75-4 noswot p200x1188c rout roll3000 neos5 neos-911970 dcmulti ran14x18-disj-8".split()
B = "rout pk1 mas76 mas74 neos5 neos-911970 mik-250-20-75-4 misc07 neos17 roll3000 neos-3083819-nubu noswot timtab1 qiu ran14x18-disj-8".split()
PL, ML = "ENOMOTO_T_MIP_PATH_AGG_MAX_LEN", "ENOMOTO_T_MIP_NODE_CUT_MAXLEN_MIN"
for s in (1, 2, 3):
    J = []
    for i, p in enumerate(dict.fromkeys(A + B)):
        arms = [("def", {})] + ([("pl3", {PL: "3"}), ("pl12", {PL: "12"})] if p in A else []) + ([("ml25", {ML: "25"}), ("ml100", {ML: "100"})] if p in B else [])
        r = (i + s) % len(arms)
        J += [[p, "ours", s, 300, f"cc_{a}", e] for a, e in arms[r:] + arms[:r]]
    json.dump(J, open(D / f"jobs_arm_s{s}.json", "w")); print(s, len(J))
