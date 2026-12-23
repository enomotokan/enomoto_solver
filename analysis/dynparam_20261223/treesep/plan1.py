"""最初の確かめ (1): 今の 3 つの値を半分・2 倍にした腕。python3 plan1.py → jobs1.json"""
import json
PROBS = ["neos-3627168-kasai", "mik-250-20-75-4", "neos5", "noswot", "misc07", "qiu", "rout", "pg", "neos-911970", "mas76"]
P = "ENOMOTO_T_MIP_TREE_SEP_"
ARMS = [("def", {}), ("r0.1", {P + "RATE": "0.1"}), ("r0.4", {P + "RATE": "0.4"}),
        ("tf0.05", {P + "TIME_FRAC": "0.05"}), ("tf0.2", {P + "TIME_FRAC": "0.2"}),
        ("lf0.125", {P + "LP_FRAC": "0.125"}), ("lf0.5", {P + "LP_FRAC": "0.5"})]
jobs = [[p, s, 300, a, e] for s in (1, 2) for p in PROBS for a, e in ARMS]
json.dump(jobs, open("jobs1.json", "w"))
print(len(jobs))
