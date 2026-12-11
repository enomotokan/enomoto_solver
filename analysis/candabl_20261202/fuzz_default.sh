#!/bin/bash
# cand4 (DEPDROP=s・ROWDOM=1・GFRST=1・VB_RELAX=1) を既定にした後の誤答の確かめ。analysis/rel240_20261202/fuzz_cand.sh と同じ 7 本を、
# 環境変数なし (新しい既定) で 1 スレッドと 4 スレッドの両方で回す。リポジトリの根から: bash analysis/candabl_20261202/fuzz_default.sh。
# ログは analysis/candabl_20261202/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/candabl_20261202/fuzz_logs; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset "$k"; done
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -2 $L/$name.log; }
for th in 1 4; do
  export ENOMOTO_MIP_THREADS=$th
  echo "#### ENOMOTO_MIP_THREADS=$th"
  run fuzz_tiny_t$th env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run fuzz_highs_t$th env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run fuzz_objint_t$th python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run fuzz_slack_t$th python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run fuzz_tiny2_t$th env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
  run fuzz_objint2_t$th python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run fuzz_slack2_t$th python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
done
