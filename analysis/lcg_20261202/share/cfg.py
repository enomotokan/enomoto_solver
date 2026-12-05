"""LCGSHARE の比べの設定 (analysis/lcg_20261202 29 節)。名前が _t1 で終われば 1 スレッド。どれも診断 ENOMOTO_MIP_LCGSHARE_DIAG を付ける (解き方は変えない)。
- def: 今の既定 (LCGBANK=pi・LCGBANK_FIX=ac)。c: 木の節を LCG へ (1)。cb: 1 + 大域の境界 (2)。cbp: 1 + 2 + 双対証明の行 (3)。"""
D = {"ENOMOTO_MIP_LCGSHARE_DIAG": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(D)
    for k in ("c", "cb", "cbp"):
        CFGS[f"{k}_{th}"] = dict(D, ENOMOTO_MIP_LCGSHARE=k)
