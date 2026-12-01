"""C 型の試作 `ENOMOTO_MIP_FC_TABSEL=1` (analysis/bighighs_20261201 の C 型) の P: 既定 (def_t1・def_t4) と 1・4 スレッドで (2026-12-01)。
形は analysis/rowdom_20261201/p/cfg.py と同じ (summ.py をそのまま使う)。"""
P1 = {  # 番号: (名前, 環境変数, 1 スレッドで回すか, 4 スレッドで回すか, 記録)
    1: ("fctabsel", {"ENOMOTO_MIP_FC_TABSEL": "1"}, True, True, "bighighs_20261201"),
}
CFGS = {"def_t1": {}, "def_t4": {}, "fctabsel_t1": {"ENOMOTO_MIP_FC_TABSEL": "1"}, "fctabsel_t4": {"ENOMOTO_MIP_FC_TABSEL": "1"}}
CFGS["dens_fc_t4"] = {"ENOMOTO_MIP_CUTSEL_DENS": "fc"}
CFGS["dens_fc_t1"] = {"ENOMOTO_MIP_CUTSEL_DENS": "fc"}
CFGS["def2_t4"] = {}
CFGS["fcmix_t4"] = {"ENOMOTO_MIP_FCMIX": "1"}
CFGS["fcmix_t1"] = {"ENOMOTO_MIP_FCMIX": "1"}
CFGS["def3_t4"] = {}
CFGS["fcmixw_t4"] = {"ENOMOTO_MIP_FCMIX": "w"}
CFGS["fcmixt_t4"] = {"ENOMOTO_MIP_FCMIX": "t"}
CFGS["fcmixi_t4"] = {"ENOMOTO_MIP_FCMIX": "1"}
CFGS["fcmixi_t1"] = {"ENOMOTO_MIP_FCMIX": "1"}
CFGS["def4_t4"] = {}
