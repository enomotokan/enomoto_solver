"""hnffull (HNFPRE の既定を full にする前の P の比べ) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
BUILD: このコミットの src (HNFPRE の既定を full にした版) でビルドして回す (run.py が src の差を確かめる)。
- bounds: 前の既定 (`ENOMOTO_MIP_HNFPRE=bounds`、根の上下限を合同式に合う値まで詰めるだけ)。summ.py の比べの基準。
- full: BUILD の既定 (環境変数なし = `full`、合同式を伝播と分枝の丸めにも使う)。"""
BUILD = "e7fea2206bac2658c0906c549748dbe65446aa05"
CANDS = {"full": {}}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"bounds_{th}"] = {"ENOMOTO_MIP_HNFPRE": "bounds"}
    CFGS[f"full_{th}"] = {}
PLAN = list(CFGS)
