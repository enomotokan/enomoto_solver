#!/bin/bash
# 型 D の切り分け: rocI-4-11 を新しい既定 (62e1aea2a 以降) で、既定・d・INTAGG=1・d+INTAGG=1 × 種 1〜3、1 スレッド 600 秒。結果は solve.jsonl
cd "$(dirname "$0")/../.."
for s in 1 2 3; do
  python3 analysis/pregd_20261128/solve.py rocI-4-11 n_def_s$s 1 600 ENOMOTO_T_MIP_SEED=$s
  python3 analysis/pregd_20261128/solve.py rocI-4-11 n_d_s$s 1 600 ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PREGD=pgd
  python3 analysis/pregd_20261128/solve.py rocI-4-11 n_agg1_s$s 1 600 ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_TREE2_INTAGG=1
  python3 analysis/pregd_20261128/solve.py rocI-4-11 n_dagg1_s$s 1 600 ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PREGD=pgd ENOMOTO_MIP_TREE2_INTAGG=1
done
