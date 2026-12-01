"""FCMIX の重みだけ (`ENOMOTO_MIP_FCMIX=w`) の P の比べの設定 (README §5.10)。名前が _t1 で終われば 1 スレッド"""
CFGS = {"def_t1": {}, "def_t4": {}, "fcmixw_t1": {"ENOMOTO_MIP_FCMIX": "w"}, "fcmixw_t4": {"ENOMOTO_MIP_FCMIX": "w"}}
# summ.py 用 (番号: (名前, 環境変数, 1 スレッド, 4 スレッド, 記録))
P1 = {"W": ("fcmixw", {"ENOMOTO_MIP_FCMIX": "w"}, True, True, "FCMIX の重みだけ")}
