"""lsboost の d・g を P で比べる (親の依頼、利用者の指示、2026-12-04) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
BUILD: 全分担をこのコミットの src でビルドして回す (run.py が src の差を確かめる)。
- def: BUILD の既定 (環境変数なし。LSBOOST の既定は `o`)。
- od: `ENOMOTO_MIP_LSBOOST=od` (d = Local-MIP の重みを上げるとき DDFW の寄付)。値は既定を置き換えるので `o` を並べる。
- og: `ENOMOTO_MIP_LSBOOST=og` (g = 主の暫定解を FJ・Local-MIP の混ぜる形の Local-MIP へ渡す)。"""
BUILD = "4f68679dd"  # 2026-12-04 の先端。cargo test 457 通過
ARMS = {"def": {}, "od": {"ENOMOTO_MIP_LSBOOST": "od"}, "og": {"ENOMOTO_MIP_LSBOOST": "og"}}
CFGS = {f"{a}_{t}": v for a, v in ARMS.items() for t in ("t1", "t4")}
PLAN = list(CFGS)
