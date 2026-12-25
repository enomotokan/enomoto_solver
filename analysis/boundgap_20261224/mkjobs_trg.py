"""木の中の再スタートの診断 (8 問 × 種 1・2 × 2 腕、1T・300 秒) の作業表。python3 mkjobs_trg.py > jobs_trg.json"""
import json
P = ["reblock115", "sct2", "traininstance2", "glass4", "csched008", "radiationm18-12-05", "neos5", "pk1"]
R = {"ENOMOTO_MIP_TREE_RESTART_GUARD": "R", "ENOMOTO_MIP_TRGAIN": "r"}
print(json.dumps([[t, p, "ours", s, 300, e] for s in (1, 2) for p in P for t, e in ([("tg_d", {}), ("tg_r", R)] if s == 1 else [("tg_r", R), ("tg_d", {})])], indent=0))
