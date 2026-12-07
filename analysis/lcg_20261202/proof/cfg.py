"""最後の証明の段の LCG の診断 (analysis/lcg_20261202 30 節) の設定。どれも 1T、診断 ENOMOTO_MIP_LCGSHARE_DIAG を付ける (解き方は変えない)。
- def: 今の既定。cbp: ENOMOTO_MIP_LCGSHARE=cbp (29 節)。
- cutF: cut に LCGSHARE=F (補助、LCG に多く時間を与える)。
- cut: 既定に、既知の最適値 z* から 1e-6 (1 + |z*|) だけ良くした値を打ち切り値 (`ENOMOTO_MIP_CUTOFF`) に与え、
  `ENOMOTO_MIP_CUTOFF_USER_TREE=1` で暫定解があるのと同じに木を進める。z* より良い解がないことの証明だけを測る (終わりは実行不能)。"""
D = {"ENOMOTO_MIP_LCGSHARE_DIAG": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(D)
    CFGS[f"cbp_{th}"] = dict(D, ENOMOTO_MIP_LCGSHARE="cbp")
    CFGS[f"cut_{th}"] = dict(D, ENOMOTO_MIP_CUTOFF_USER_TREE="1")
    # 補助 (cutF): cut に ENOMOTO_MIP_LCGSHARE=F (確かめ用の道) を足し、取り分によらずノードごとに LCG を 0.002 秒回す。LCG に時間を多く与えたら閉じるかを見る
    CFGS[f"cutF_{th}"] = dict(D, ENOMOTO_MIP_CUTOFF_USER_TREE="1", ENOMOTO_MIP_LCGSHARE="F")
# 既知の最適値 (scripts/miplib2017-v31.solu、どれも最小化)
OPT = {"sct2": -230.9891623, "tr12-30": 130596.0, "reblock115": -36800603.2332, "bppc4-08": 53.0, "mas74": 11801.18572, "assign1-5-8": 212.0,
       "glass-sc": 23.0, "neos-3627168-kasai": 988585.62, "supportcase26": 1745.123813, "neos-2657525-crna": 1.810748}
CUT = {k: v - 1e-6 * (1 + abs(v)) for k, v in OPT.items()}
