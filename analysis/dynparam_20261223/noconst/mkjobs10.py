"""b2 で 1 ノードあたりが重くなる元の切り分け: python3 mkjobs10.py → jobs10.json (../sweep_lp/run_ir.py で命令数を数える)
gen-ip002 は b2 で 1T・4T の 8 本とも 1 秒あたりのノード数が減った (1T 0.83〜0.91、4T 0.54〜0.86)。4 個を 1 つずつ入れて、同じノード数の命令数を比べる。"""
import json
NL = {"gen-ip002": 25000, "gen-ip054": 25000, "mas74": 20000, "mas76": 20000, "supportcase26": 4000}
A = {"def": {}, "crow1": 1, "cppz": 1, "kfrac": 1, "kmax": 1, "b2": 1}
J = [[p, 3, 600, a, 1, {**({} if a == "def" else {"ENOMOTO_MIP_NOCONST": a}), "ENOMOTO_MIP_NODE_LIMIT": str(n)}] for p, n in NL.items() for a in A]
json.dump(J, open("jobs10.json", "w")); print(len(J))
