"""試作 `ENOMOTO_MIP_DLSTRICT=1` (analysis/overrun_20261202 の 7 節、期限の後に回る LP の入口・強分枝の子の束・従の開始・1T の FJ に期限の確かめ) の P の設定
(run.py・plan.py・summ.py は ../p の写し)。名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド。
P (plan.py → shards.json): MIPLIB の 58 問 × 種 1〜3 × {def, ds} × {1T, 4T}、60 秒、696 回、4 分担 (0 HJZ2、1 GtSC、2 HsTC、3 GcYE)。"""
G = {"ENOMOTO_MIP_DLSTRICT": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"ds_{th}"] = dict(G)
P1 = {1: ("ds", G, True, True, "overrun_20261202/pds")}
PLAN = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "ds")]
