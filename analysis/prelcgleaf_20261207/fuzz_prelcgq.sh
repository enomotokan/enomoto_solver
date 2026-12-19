#!/bin/bash
# PRELCG の q (前処理の LCG の葉で LP を解く形、analysis/prelcgleaf_20261207) の誤答の確かめ。
# fuzz_lcgthread.sh と同じ 11 本に、連続列のある乱数の問題 (固定費の網: scripts/mip_fuzz_fixed_charge.py と Gm3w の fuzz_fc_big.py) を足し、
# 1T・4T で回す。値は PRELCG_V で変える (既定 1q)。診断の行 (PRELCG_DIAG) から、葉の LP の道を通った回を数える。
# リポジトリの根から: bash analysis/prelcgleaf_20261207/fuzz_prelcgq.sh。ログは analysis/prelcgleaf_20261207/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/prelcgleaf_20261207/fuzz_logs; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset "$k"; done
export ENOMOTO_MIP_PRELCG=${PRELCG_V:-1q} ENOMOTO_MIP_PRELCG_DIAG=1
for th in 1 4; do
  export ENOMOTO_MIP_THREADS=$th
  echo "#### ENOMOTO_MIP_THREADS=$th PRELCG=$ENOMOTO_MIP_PRELCG"
  run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/${name}_t$th.log 2>&1; echo "rc=$? 葉の LP を解いた回 $(grep -c '"leaf_lps": [1-9]' $L/${name}_t$th.log)"; grep -v '^PRELCG' $L/${name}_t$th.log | tail -2; }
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
  run fuzz_fc python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run fuzz_fc_big python3 analysis/lcgleafq_20261207/fuzz_fc_big.py 100 0
done
