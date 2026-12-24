"""札 1 つずつの確かめの作業表 jobs_scr.json (1T・種 3・200 秒・直列)。同じ問題の腕は続けて回す。"""
import json
SUB = ["10teams", "h80x6320d", "neos-860300"]
USE = {"probe": ["beavma", "dcmulti", "mzzv42z", "30n20b8", "neos-3083819-nubu", "rout", "misc07"],
       "gap1": ["qiu", "neos-911970", "neos-1456979", "bppc4-08"],
       "objr": ["exp-1-500-5-5", "timtab1", "p200x1188c", "mc11", "mas76", "fiber", "qnet1"],
       "sub": ["gen-ip054", "noswot", "mas76", "pk1", "mc11", "binkar10_1", "rout"]}
ps = list(dict.fromkeys(SUB + [p for v in USE.values() for p in v]))
J = []
for p in ps:
    J.append([p, "ours", 3, 200, "scr_def", {}])
    J += [[p, "ours", 3, 200, "scr_" + a, {"ENOMOTO_MIP_OUTCOME_PRE": a}] for a, v in USE.items() if p in v + SUB]
json.dump(J, open("jobs_scr.json", "w")); print(len(J), len(ps))
