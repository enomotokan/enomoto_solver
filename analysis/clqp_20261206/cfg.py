"""clqp (traininstance6 4T の直しの試作を P で測る、2026-12-06) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
台本 (run.py・plan.py・summ.py) は analysis/candp2_20261203 の写し。記録は README.md、試作の中身は analysis/regress_20261205/traininstance6_fix.md。
- def: BUILD の既定 (環境変数なし)。
- clq: 含意の 2 項のカットを clique の表で束ねる (ENOMOTO_MIP_IMPLBD_CLQ=1)。
- t0d: 根で一度も効かなかったカットの行を木の前に外す (ENOMOTO_MIP_TREE0DROP=1)。
- clqt0d: 両方。"""
BUILD = "6febbe593"  # 2026-12-06 の先端の src (LCGTBL の既定化の後。check_default 全部一致、cargo test 463)。fuzz は 3c083e38b で回した (違いは PREMARG r の直し・LCGTBL などで、IMPLBD_CLQ・TREE0DROP の道は変わらない)
CANDS = {"clq": {"ENOMOTO_MIP_IMPLBD_CLQ": "1"}, "t0d": {"ENOMOTO_MIP_TREE0DROP": "1"},
         "clqt0d": {"ENOMOTO_MIP_IMPLBD_CLQ": "1", "ENOMOTO_MIP_TREE0DROP": "1"}}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    for name, env in CANDS.items():
        CFGS[f"{name}_{th}"] = dict(env)
PLAN = list(CFGS)
