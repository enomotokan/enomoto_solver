"""試作 `ENOMOTO_MIP_GFRST` (analysis/treebound_20261201 3 節、型 D) の P の設定 (run.py・plan.py・summ.py は analysis/whyoff_20261130/p の写し)。
名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド (run.py の TH)。
P (plan.py → shards.json): MIPLIB の 58 問 × 種 1〜3 × {def, gfrst} × {1T, 4T}、60 秒、696 回。同じ (問題, 種) の設定は同じ分担で続けて解く。"""
G = {"ENOMOTO_MIP_GFRST": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"gfrst_{th}"] = dict(G)
P1 = {1: ("gfrst", G, True, True, "treebound_20261201/p")}
PLAN = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "gfrst")]
