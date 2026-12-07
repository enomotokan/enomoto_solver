#!/bin/bash
# CLSIMP (学んだ節の包摂・vivification、analysis/clsimp_20261207) の誤答の確かめ。fuzz_lcgthread.sh と同じ 11 本に、連続列のある
# 固定費の網 2 本を足し、ENOMOTO_MIP_CLSIMP=1 (全部の文字) と確かめの診断 (ENOMOTO_MIP_CLSIMP_CHECK=1: 縮めた節を、作り直す前の溜めと
# それまでに縮めた節で確かめる) をつけて、1T・4T で回す。PRELCG は PRELCG_V で変える (既定は付けない)。
# リポジトリの根から: [PRELCG_V=A] bash analysis/clsimp_20261207/fuzz_clsimp.sh。ログは analysis/clsimp_20261207/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/clsimp_20261207/fuzz_logs; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset "$k"; done
export ENOMOTO_MIP_CLSIMP=1 ENOMOTO_MIP_CLSIMP_CHECK=1 ENOMOTO_MIP_CLSIMP_DIAG=1
TAG=def
if [ -n "${PRELCG_V:-}" ]; then export ENOMOTO_MIP_PRELCG=$PRELCG_V; TAG=pre$PRELCG_V; fi
for th in 1 4; do
  export ENOMOTO_MIP_THREADS=$th
  echo "#### ENOMOTO_MIP_THREADS=$th PRELCG=${PRELCG_V:-}"
  run() { name=$1; shift; f=$L/${name}_${TAG}_t$th.log; echo "== $name: $*"; "$@" > $f 2>&1; echo "rc=$? 確かめの失敗 $(grep -c 'CLSIMP: check failed' $f) 最後の通算 $(grep '^CLSIMP: {' $f | tail -1 | cut -c9-)"; grep -v '^CLSIMP' $f | grep -E 'bad|mismatches' | tail -1; }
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
