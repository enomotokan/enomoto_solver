"""MCF の欠けた節点の行を補う試作 (analysis/mcfrepair_20261130) の P: 既定 (def_t1・def_t4) と `ENOMOTO_MIP_MCF_REPAIR=a` を 1・4 スレッドで (2026-12-01、親の依頼)。
形は analysis/degenbr_20261130/p/cfg.py と同じ (summ.py をそのまま使う)。"""
P1 = {  # 番号: (名前, 環境変数, 1 スレッドで回すか, 4 スレッドで回すか, 記録)
    1: ("mcfrep", {"ENOMOTO_MIP_MCF_REPAIR": "a"}, True, True, "mcfrepair_20261130"),
}
CFGS = {"def_t1": {}, "def_t4": {}, "mcfrep_t1": {"ENOMOTO_MIP_MCF_REPAIR": "a"}, "mcfrep_t4": {"ENOMOTO_MIP_MCF_REPAIR": "a"}}
