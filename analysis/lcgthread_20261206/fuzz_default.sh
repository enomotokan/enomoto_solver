#!/bin/bash
# LCGTHREAD=efi を既定にした後の誤答の確かめ (既定のまま、ENOMOTO_ の環境変数は全部外す)。fuzz_lcgthread.sh と同じ 11 本を
# 1T・4T・4T でメモリの上限を絞ったもの (ENOMOTO_T_MIP_MEMGUARD_LIMIT=3 億バイト。写しを持てない道を通す) で回す。
# リポジトリの根から: bash analysis/lcgthread_20261206/fuzz_default.sh。ログは analysis/lcgthread_20261206/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/lcgthread_20261206/fuzz_logs; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset "$k"; done
for mode in t1 t4 t4lim; do
  unset ENOMOTO_T_MIP_MEMGUARD_LIMIT
  case $mode in t1) export ENOMOTO_MIP_THREADS=1;; t4) export ENOMOTO_MIP_THREADS=4;; t4lim) export ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_MEMGUARD_LIMIT=300000000;; esac
  echo "#### $mode"
  run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/${name}_def_$mode.log 2>&1; echo "rc=$?"; tail -2 $L/${name}_def_$mode.log; }
  run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
  run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
  run fuzz_sym python3 scripts/mip_fuzz_symmetric.py 300 0
  run fuzz_sym2 python3 scripts/mip_fuzz_symmetric.py 100 1000 2
  run fuzz_symdyn python3 analysis/symdyn_20261110/fuzz_symdyn.py 300 0
  run fuzz_mcf python3 scripts/mip_fuzz_mcf.py 300 0
done
