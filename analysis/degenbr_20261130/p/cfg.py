"""DEGEN_BRANCH (analysis/degenbr_20261130) の P: 既定 (def_t1・def_t4) と試作 `ENOMOTO_MIP_DEGEN_BRANCH=1`・`=l` を 1・4 スレッドで (2026-11-30、親の依頼)。
形は analysis/pregd_20261128/pgp/cfg.py と同じ (summ.py をそのまま使う)。"""
P1 = {  # 番号: (名前, 環境変数, 1 スレッドで回すか, 4 スレッドで回すか, 記録)
    1: ("degbr", {"ENOMOTO_MIP_DEGEN_BRANCH": "1"}, True, True, "degenbr_20261130"),
    2: ("degl", {"ENOMOTO_MIP_DEGEN_BRANCH": "l"}, True, True, "degenbr_20261130"),
}
CFGS = {"def_t1": {}, "def_t4": {}, "degbr_t1": {"ENOMOTO_MIP_DEGEN_BRANCH": "1"}, "degbr_t4": {"ENOMOTO_MIP_DEGEN_BRANCH": "1"},
        "degl_t1": {"ENOMOTO_MIP_DEGEN_BRANCH": "l"}, "degl_t4": {"ENOMOTO_MIP_DEGEN_BRANCH": "l"}}
