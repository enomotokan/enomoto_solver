#!/bin/bash
# NODECAP_FIX の fuzz 一式 (../alternate_20261225/fuzz.sh と同じ問題)。bash nodecap_fuzz.sh <文字> <python/ の置き場> <ログの置き場> [本数 4] [スレッド 1]
# `x` を付けると、わざと切る。r・b を通った回数、panic を数える。台本の答え合わせの結果は末尾の行
set -u
T=${5:-1} V=$1; export PYTHONPATH=$2; L=$3/v$V-t$T; J=${4:-4}; mkdir -p $L; cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=$T ENOMOTO_MIP_NODECAP_FIX=$V ENOMOTO_MIP_NODECAP_DIAG=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REL_GAP=1e-9 $(case $V in *x*) echo ENOMOTO_T_MIP_HGS_PLUNGE_NODES=2 ENOMOTO_T_MIP_HCM_PLUNGE_NODES=2;; esac) OPENBLAS_NUM_THREADS=1 L
one() {
  n=$1; shift; python3 "$@" > $L/$n.log 2> $L/$n.err; rc=$?
  echo "$n rc=$rc r で飛ばした $(grep -c "^NODECAPLP.* fix r" $L/$n.err) b で戻した $(grep -c "^NODECAPLP.* fix b" $L/$n.err) WARN $(grep -c "WARNING" $L/$n.err) panic $(grep -c panicked $L/$n.err) | $(tail -1 $L/$n.log)"
  tail -c 200000 $L/$n.err > $L/$n.err.t; mv $L/$n.err.t $L/$n.err
}
export -f one
P=benchmarks/equiv2_bug_20261022/fuzz_tiny.py; O=analysis/objint_20261112/fuzz_objint.py; S=analysis/wrongans_20261112/seed14/fuzz_slack.py
xargs -P $J -L 1 bash -c 'one "$@"' _ <<X
fuzz_tiny $P 400 0
fuzz_highs scripts/mip_fuzz_vs_highs.py 300 0
fuzz_objint $O 1000 0
fuzz_slack $S 1000 0
fuzz_tiny2 $P 400 1000
fuzz_objint2 $O 1000 5000
fuzz_slack2 $S 1000 5000
fuzz_bigbound scripts/mip_fuzz_bigbound.py 1000 0
fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
fuzz_clique scripts/mip_fuzz_clique.py 500 0
fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
fuzz_genlazy scripts/mip_fuzz_genlazy.py 500 0
fuzz_symmetric scripts/mip_fuzz_symmetric.py 200 0
fuzz_components scripts/mip_fuzz_components.py 200 0
fuzz_mcf scripts/mip_fuzz_mcf.py 200 0
fuzz_alt0 analysis/alternate_20261225/fuzz_alt.py 400 0000
fuzz_alt1 analysis/alternate_20261225/fuzz_alt.py 400 1000
fuzz_alt2 analysis/alternate_20261225/fuzz_alt.py 400 2000
fuzz_alt3 analysis/alternate_20261225/fuzz_alt.py 400 3000
X
