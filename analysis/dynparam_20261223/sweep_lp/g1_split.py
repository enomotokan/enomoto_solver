"""g1_p58.py で mrg の道筋が違った問題を、値 1 つずつに分けて走らせる。python3 g1_split.py g1_p58.jsonl"""
import json, sys
import g1_p58 as g
g.A.update({"s_uab": {"ENOMOTO_T_U_HYPER_ABORT": "0.1"}, "s_pli": {"ENOMOTO_T_PRICE_LIST_DENSITY": "1"}, "s_drh": {"ENOMOTO_T_DENSE_RHS_FRACTION": "1"}, "s_drh35": {"ENOMOTO_T_DENSE_RHS_FRACTION": "0.35"}})
for p in g.P:
    if (p, "mrg") in g.R and (p, "def") in g.R and g.R[p, "mrg"]["key"] != g.R[p, "def"]["key"]:
        d = g.R[p, "def"]
        print("分け", p, *[a + ("" if g.go(p, a, 300, d["nl"])["key"] == d["key"] else "*") for a in ("s_uab", "s_pli", "s_drh", "s_drh35")], flush=True)
