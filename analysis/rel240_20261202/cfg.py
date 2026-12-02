"""rel240 (MIPLIB 240 問、PyPI 0.2.1 と今の既定・既定の候補の比べ) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (別の venv `<repo>/.v021env`、`sh scripts/setup_pypi.sh 0.2.1 <wheel>` で作る。run.py がその python で同じ worker を動かす)。
- def: ブランチの固定した版 (README の版) の既定。
- cand: def に、まだ既定でない候補を全部足したもの。値と出どころ:
  - ENOMOTO_MIP_DEPDROP=s (analysis/depdrop3_20261201: 従属な等式を消し、MCF・クリークの網は消す前の行から作る。誤答 0 の fuzz 済み)
  - ENOMOTO_MIP_ROWDOM=1 (analysis/rowdom_20261201: 支配される不等式の側を外す。`=c` は数えるだけなので `=1`)
  - ENOMOTO_MIP_GFRST=1 (analysis/treebound_20261201 §5、bighighs の D: 根の GLOBALFIX の固定を再スタートの判定に数える)
  - ENOMOTO_MIP_VB_RELAX=1 (analysis/treebound_20261201 §7、bighighs の D: CMIR の連続列の置き換えを HiGHS の規則にする)"""
CAND = {"ENOMOTO_MIP_DEPDROP": "s", "ENOMOTO_MIP_ROWDOM": "1", "ENOMOTO_MIP_GFRST": "1", "ENOMOTO_MIP_VB_RELAX": "1"}
CFGS = {"v021_t1": {}, "v021_t4": {}, "def_t1": {}, "def_t4": {}, "cand_t1": dict(CAND), "cand_t4": dict(CAND)}
