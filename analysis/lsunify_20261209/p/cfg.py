"""LSUNIFY の P の設定 (段 4、親の依頼・利用者の承認、2026-12-09)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
BUILD: 全分担をこのコミットの src でビルドして回す (run.py が src の差を確かめる)。
- def: BUILD の既定 (環境変数なし)。
- m: `ENOMOTO_MIP_LSUNIFY=m` (段 2: 点・重みを分け合い、腕の配分は今の fj_lmip_mix と同じ)。1T は `mr` (根の同期の FJ2 の代わりにも回す)。
- tf: `ENOMOTO_MIP_LSUNIFY=tf` (段 3: Thompson 抽出 + flip の腕)。1T は `tfr`。"""
BUILD = "de167a22e"  # 2026-12-09、r の手間の上限を直した版 (前は 5fdf37bbd。1T の m・tf の行は取り直す)
ARMS = {"def": ({}, {}), "m": ({"ENOMOTO_MIP_LSUNIFY": "mr"}, {"ENOMOTO_MIP_LSUNIFY": "m"}), "tf": ({"ENOMOTO_MIP_LSUNIFY": "tfr"}, {"ENOMOTO_MIP_LSUNIFY": "tf"})}
CFGS = {f"{a}_{t}": v[i] for a, v in ARMS.items() for i, t in enumerate(("t1", "t4"))}
PLAN = list(CFGS)
