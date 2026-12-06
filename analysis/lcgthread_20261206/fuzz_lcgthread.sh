#!/bin/bash
# LCGTHREAD=1 (LCG の専用のスレッド、analysis/lcgthread_20261206) の誤答の確かめ。analysis/rel240_20261202/fuzz_cand.sh と同じ 7 本と、対称性・流量の保存の式をもつ問題の 4 本を、
# LCGTHREAD=1 の 4 スレッドで (1 スレッドでは使わないので道筋は今のまま) 回す。リポジトリの根から: bash analysis/lcgthread_20261206/fuzz_lcgthread.sh。
# ログは analysis/lcgthread_20261206/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/lcgthread_20261206/fuzz_logs; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset "$k"; done
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -2 $L/$name.log; }
export ENOMOTO_MIP_LCGTHREAD=${LCGTHREAD_V:-1}  # 値は LCGTHREAD_V で変える (段 2 は ef)
for th in 4; do
  export ENOMOTO_MIP_THREADS=$th
  echo "#### ENOMOTO_MIP_THREADS=$th"
  run fuzz_tiny_t$th env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run fuzz_highs_t$th env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run fuzz_objint_t$th python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run fuzz_slack_t$th python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run fuzz_tiny2_t$th env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
  run fuzz_objint2_t$th python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run fuzz_slack2_t$th python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
  # 対称性のある問題・流量の保存の式 (従属な等式) をもつ問題
  run fuzz_sym_t$th python3 scripts/mip_fuzz_symmetric.py 300 0
  run fuzz_sym2_t$th python3 scripts/mip_fuzz_symmetric.py 100 1000 2
  run fuzz_symdyn_t$th python3 analysis/symdyn_20261110/fuzz_symdyn.py 300 0
  run fuzz_mcf_t$th python3 scripts/mip_fuzz_mcf.py 300 0
done
