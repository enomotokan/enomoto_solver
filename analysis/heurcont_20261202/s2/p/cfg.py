"""試作 `ENOMOTO_MIP_LMIP_CONTLP=1` (analysis/heurcont_20261202/s2、Local-MIP の可能解で整数を固定し連続変数を双対単体法の温かい再開で解き直す) の P の設定
(run.py・plan.py・summ.py は ../../../overrun_20261202/p の写し)。名前が _t1 で終われば 1 スレッド、そうでなければ 4 スレッド (run.py の TH)。
P (plan.py → shards.json): MIPLIB の 58 問 × 種 1〜3 × {def, clp} × {1T, 4T}、60 秒、696 回。同じ (問題, 種) の設定は同じ分担で続けて解く。"""
G = {"ENOMOTO_MIP_LMIP_CONTLP": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"clp_{th}"] = dict(G)
P1 = {1: ("clp", G, True, True, "heurcont_20261202/s2/p")}
PLAN = [f"{c}_{th}" for th in ("t1", "t4") for c in ("def", "clp")]
