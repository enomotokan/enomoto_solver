"""blocklns の設定 (analysis/blocklns_20261211)。名前の末尾 _t1 は 1 スレッド、_t4 は 4 スレッド。
def: 今の既定。blk: ENOMOTO_MIP_BLOCKLNS=1 (行の塊に沿った違反を許す大近傍探索)。cst: ENOMOTO_MIP_ALNS_CST=rg (ALNS-CP の制約で選ぶ近傍 2 本、比べ用)。"""
BASE = {"def": {}, "blk": {"ENOMOTO_MIP_BLOCKLNS": "1"}, "cst": {"ENOMOTO_MIP_ALNS_CST": "rg"}}
CFGS = {}
for k, v in BASE.items():
    for t in ("t1", "t4"):
        CFGS[f"{k}_{t}"] = dict(v)
