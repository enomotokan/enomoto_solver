"""ROWDOM (analysis/rowdom_20261201) の P: 既定 (def_t1・def_t4) と試作 `ENOMOTO_MIP_ROWDOM=1` を 1・4 スレッドで (2026-12-01、親の依頼)。
形は analysis/degenbr_20261130/p/cfg.py と同じ (summ.py をそのまま使う)。"""
P1 = {  # 番号: (名前, 環境変数, 1 スレッドで回すか, 4 スレッドで回すか, 記録)
    1: ("rowdom", {"ENOMOTO_MIP_ROWDOM": "1"}, True, True, "rowdom_20261201"),
}
CFGS = {"def_t1": {}, "def_t4": {}, "rowdom_t1": {"ENOMOTO_MIP_ROWDOM": "1"}, "rowdom_t4": {"ENOMOTO_MIP_ROWDOM": "1"}}
