"""nodewarm (README) の比べの設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
形は analysis/t1primal_20261126/cfg.py と同じ (summ.py・plan.py・run.py はその写し)。
- rm: 試作 `ENOMOTO_MIP_RESTORE_MAP=b` (待ち行列のノードの保存した基底で効いていて外されたカットを足し直し、保存した基底をそのまま置く) +
  `ENOMOTO_MIP_HL2_D2=r` (足し直した行は効かなくなったらすぐ外す)。
- nc: 試作 `ENOMOTO_MIP_NODECAP0=1` (木の最初のノードの LP の上限の平均に根の LP を使う)。
- P (plan.py → shards_P.json): MIPLIB の 58 問 × 種 1〜3 × {def_t1, rm_t1, def_t4, rm_t4}、60 秒。"""
RM = {"ENOMOTO_MIP_RESTORE_MAP": "b", "ENOMOTO_MIP_HL2_D2": "r"}
CFGS = {"def_t1": {}, "def_t4": {}, "rm_t1": dict(RM), "rm_t4": dict(RM),
        "nc_t1": {"ENOMOTO_MIP_NODECAP0": "1"}, "nc_t4": {"ENOMOTO_MIP_NODECAP0": "1"}}
P1 = {1: ("rm", CFGS["rm_t1"], True, True, "nodewarm_20261129")}
PLAN = ["def_t1", "rm_t1", "def_t4", "rm_t4"]
