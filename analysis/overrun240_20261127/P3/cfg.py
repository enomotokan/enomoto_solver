"""研磨の基底の引き継ぎ `ENOMOTO_MIP_POLISH_REUSE=b` (src/mip/mod.rs の `polish_reuse_on`) の P の計測の設定。名前の終わり (_t2・_t4) がスレッドの数。
既定は 15 節の今の既定。1 スレッドは裏の研磨がなく変わらないので回さない。P1 の値は (名前, 環境変数, 1 スレッド, 2 スレッド, 4 スレッド, 記録の場所)。"""
P1 = {1: ("B", {"ENOMOTO_MIP_POLISH_REUSE": "b"}, False, True, True, "overrun240_20261127")}
CFGS = {}
for k, (name, env, t1, t2, t4, _) in P1.items():
    for th, on in (("t1", t1), ("t2", t2), ("t4", t4)):
        if on:
            CFGS[f"def_{th}"] = {}
            CFGS[f"{name}_{th}"] = env
