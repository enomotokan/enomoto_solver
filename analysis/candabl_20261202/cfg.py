"""candabl (既定の候補 cand の部品の切り分け) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
cand は analysis/rel240_20261202/cfg.py と同じ 4 部品 (D・R・G・V)。
- def: 固定の版 de61ce3414 の既定。cand: 4 部品を全部足したもの。
- pX: def に部品 X だけを足したもの。mX: cand から部品 X だけを外したもの。
  D = ENOMOTO_MIP_DEPDROP=s、R = ENOMOTO_MIP_ROWDOM=1、G = ENOMOTO_MIP_GFRST=1、V = ENOMOTO_MIP_VB_RELAX=1。"""
PARTS = {"D": ("ENOMOTO_MIP_DEPDROP", "s"), "R": ("ENOMOTO_MIP_ROWDOM", "1"), "G": ("ENOMOTO_MIP_GFRST", "1"), "V": ("ENOMOTO_MIP_VB_RELAX", "1")}
CAND = dict(PARTS.values())
BASE = {"def": {}, "cand": dict(CAND)}
for x, (k, v) in PARTS.items():
    BASE["p" + x] = {k: v}
    BASE["m" + x] = {kk: vv for kk, vv in CAND.items() if kk != k}
NAMES = ["def", "cand"] + ["p" + x for x in PARTS] + ["m" + x for x in PARTS]
CFGS = {f"{n}_{th}": dict(BASE[n]) for n in NAMES for th in ("t1", "t4")}
# 7 節 (2026-12-03、cand4 を既定にした後の先端): now は今の既定 (4 部品とも入る)。nowX0 は今の既定から部品 X だけを `=0` で外す。now0 は 4 つとも外す (前の既定)
for th in ("t1", "t4"):
    CFGS[f"now_{th}"] = {}
    for x, (k, v) in PARTS.items():
        CFGS[f"now{x}0_{th}"] = {k: "0"}
    CFGS[f"now0_{th}"] = {k: "0" for k, _ in PARTS.values()}
# 8 節: 消す代わりに LP にだけ自由な行として渡す (`ENOMOTO_MIP_PRESOLVE_DEPEQ=1`、MIP の行・伝播・発見法には残す) 形を、DEPDROP を外して比べる
for th in ("t1", "t4"):
    CFGS[f"nowD0Q_{th}"] = {"ENOMOTO_MIP_DEPDROP": "0", "ENOMOTO_MIP_PRESOLVE_DEPEQ": "1"}
# 9 節: A = `ENOMOTO_MIP_DEPDROP=sh` (消した従属な等式を局所探索の問題にだけ足す)、B = 消さずに LP にだけ自由な行 (`DEPDROP=0` + `PRESOLVE_DEPEQ=1`)、
# 今の既定 now (`DEPDROP=s`) と比べる
for th in ("t1", "t4"):
    CFGS[f"nowA_{th}"] = {"ENOMOTO_MIP_DEPDROP": "sh"}
    CFGS[f"nowB_{th}"] = {"ENOMOTO_MIP_DEPDROP": "0", "ENOMOTO_MIP_PRESOLVE_DEPEQ": "1"}
    # 10 節: B+sym (B に、対称性の検出のときだけ従属な等式を除く `y` を足す)
    CFGS[f"nowBy_{th}"] = {"ENOMOTO_MIP_DEPDROP": "0", "ENOMOTO_MIP_PRESOLVE_DEPEQ": "y"}
