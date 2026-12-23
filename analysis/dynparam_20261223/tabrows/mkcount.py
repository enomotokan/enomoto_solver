"""候補 Z の数えの作業表 (P58 × 種 1、1T・300 秒、DYNCOUNT=1) を 4 つに分けて書く。python3 mkcount.py"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
P = [j[0] for j in json.load(open(D.parent / "jobs_dc.json"))]
for k in range(4):
    json.dump([[p, "ours", 1, 300, "Zcnt", {"ENOMOTO_MIP_DYNCOUNT": "1"}] for p in P[k::4]], open(D / f"jobs_cnt{k}.json", "w"))
