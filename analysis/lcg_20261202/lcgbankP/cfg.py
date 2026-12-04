"""LCGBANK の P での比べ (analysis/lcg_20261202 25 節) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。"""
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"p_{th}"] = {"ENOMOTO_MIP_LCGBANK": "p"}
    CFGS[f"pi_{th}"] = {"ENOMOTO_MIP_LCGBANK": "pi"}
