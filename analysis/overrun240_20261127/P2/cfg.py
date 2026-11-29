"""内点法の研磨 `ENOMOTO_MIP_POLISH_IPM=i` (src/mip/mod.rs の `polish_ipm_on`) の P の計測の設定。名前の終わり (_t1・_t2・_t4) がスレッドの数 (run.py の TH)。
既定は 14 節の新しい既定 (POLISH_PRESOLVE=1 + OVERRUN240=p + POLISH_BG=i)。P1 の値は (名前, 環境変数, 1 スレッド, 2 スレッド, 4 スレッド, 記録の場所)。"""
P1 = {1: ("I", {"ENOMOTO_MIP_POLISH_IPM": "i"}, True, True, True, "overrun240_20261127")}
CFGS = {}
for k, (name, env, t1, t2, t4, _) in P1.items():
    for th, on in (("t1", t1), ("t2", t2), ("t4", t4)):
        if on:
            CFGS[f"def_{th}"] = {}
            CFGS[f"{name}_{th}"] = env
