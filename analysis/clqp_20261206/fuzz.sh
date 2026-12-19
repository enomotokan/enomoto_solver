#!/bin/bash
# clq・clqt0d の誤答の確かめ: comboharm の fuzz 7 本を 1T・4T で、加えて clique 型と固定費型の生成器を HiGHS と突き合わせる。
# リポジトリの根から: bash analysis/clqp_20261206/fuzz.sh > analysis/clqp_20261206/fuzz.out 2>&1。ログは logs_fuzz_* (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
export FUZZ_VENV=/usr/local
for th in 1 4; do
  echo "#### clqt0d ${th}T (fuzz 7 本)"
  ENOMOTO_MIP_THREADS=$th bash analysis/comboharm_20261124/fuzz.sh clqp_clqt0d_t$th ENOMOTO_MIP_IMPLBD_CLQ=1 ENOMOTO_MIP_TREE0DROP=1
  for g in clique fixed_charge; do
    echo "#### clqt0d ${th}T mip_fuzz_$g 300"
    ENOMOTO_MIP_THREADS=$th ENOMOTO_MIP_IMPLBD_CLQ=1 ENOMOTO_MIP_TREE0DROP=1 ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_$g.py 300 0 2>&1 | grep -vE '^(MIP|Result|Solving)' | tail -3
  done
done
