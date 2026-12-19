#!/bin/bash
# LIFTEXPL の誤答の確かめ: comboharm の fuzz 7 本を 1T・4T で、加えて clique 型・固定費型の生成器を HiGHS と突き合わせる。
# 検算の診断 (ENOMOTO_MIP_LIFTEXPL_DIAG=1) をつけ、検算の失敗 (標準エラーの "LIFTEXPL check failed") も数える。
# リポジトリの根から: bash analysis/liftexpl_20261207/fuzz.sh <値 (例 tl)> > analysis/liftexpl_20261207/fuzz_<値>.out 2>&1。ログは logs_fuzz_* (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
export FUZZ_VENV=/usr/local
v=$1
for th in 1 4; do
  echo "#### LIFTEXPL=$v ${th}T (fuzz 7 本)"
  ENOMOTO_MIP_THREADS=$th bash analysis/comboharm_20261124/fuzz.sh liftexpl_${v}_t$th ENOMOTO_MIP_LIFTEXPL=$v ENOMOTO_MIP_LIFTEXPL_DIAG=1
  echo "check failed lines: $(cat analysis/comboharm_20261124/logs_fuzz_liftexpl_${v}_t$th/*.log | grep -c 'LIFTEXPL check failed')"
  for g in clique fixed_charge; do
    echo "#### LIFTEXPL=$v ${th}T mip_fuzz_$g 300"
    ENOMOTO_MIP_THREADS=$th ENOMOTO_MIP_LIFTEXPL=$v ENOMOTO_MIP_LIFTEXPL_DIAG=1 ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_$g.py 300 0 > /tmp/claude-0/-home-user-enomoto-solver/75d2d71c-e22c-594c-9176-3d7cc5017208/scratchpad/fz_$g.log 2>&1
    grep -vE '^(MIP|Result|Solving)' /tmp/claude-0/-home-user-enomoto-solver/75d2d71c-e22c-594c-9176-3d7cc5017208/scratchpad/fz_$g.log | tail -2
    echo "check failed lines: $(grep -c 'LIFTEXPL check failed' /tmp/claude-0/-home-user-enomoto-solver/75d2d71c-e22c-594c-9176-3d7cc5017208/scratchpad/fz_$g.log)"
  done
done
