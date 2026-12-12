"""試作 `ENOMOTO_MIP_VB_RELAX` (analysis/treebound_20261201 §7、GZRx) の P の設定 (run.py・plan.py・summ.py は ../p の写し)。
名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド (run.py の TH)。
P (plan.py → shards.json): MIPLIB の 58 問 × 種 1〜3 × {def, vbrelax} × {1T, 4T}、60 秒、696 回、4 分担 (0 H7if、1 HJZ2、2 Ei45、3 FinV)。同じ (問題, 種) の設定は同じ分担で続けて解く。"""
G = {"ENOMOTO_MIP_VB_RELAX": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"vbrelax_{th}"] = dict(G)
P1 = {1: ("vbrelax", G, True, True, "treebound_20261201/pvb")}
PLAN = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "vbrelax")]
