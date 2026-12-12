"""LU_REFAC_BAL を外した形の 240 問 (analysis/refacbal_20261130、親の依頼・利用者の承認) の設定: 既定と nobal (ENOMOTO_LU_REFAC_BAL=0、11-27 より前の形)。
名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。"""
NOBAL = {"ENOMOTO_LU_REFAC_BAL": "0"}
CFGS = {"def_t1": {}, "def_t4": {}, "nobal_t1": dict(NOBAL), "nobal_t4": dict(NOBAL)}
