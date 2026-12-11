"""試作 `ENOMOTO_MIP_OVERRUN_DL` (analysis/overrun_20261202、最後の研磨のどの段にも求解の期限を渡す) の P の設定 (run.py・plan.py・summ.py は ../../treebound_20261201/pvb の写し)。
名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド (run.py の TH)。
P (plan.py → shards.json): MIPLIB の 58 問 × 種 1〜3 × {def, odl} × {1T, 4T}、60 秒、696 回、4 分担。同じ (問題, 種) の設定は同じ分担で続けて解く。"""
G = {"ENOMOTO_MIP_OVERRUN_DL": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"odl_{th}"] = dict(G)
P1 = {1: ("odl", G, True, True, "overrun_20261202/p")}
PLAN = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "odl")]
