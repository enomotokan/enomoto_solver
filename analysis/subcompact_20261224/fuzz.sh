#!/bin/bash
# subcompact の fuzz 一式 (prrfuzz.sh と同じ 15 本)。bash fuzz.sh <スレッド数> <印 0|1> <python/ の置き場> <ログの置き場> [同時に回す本数 4]
# SUBCOMPACT_LOG で、詰めた回数 (SUBCOMPACT:) と戻した解の照合 (SUBCOMPACT_CHECK: ok / BAD) も数える。
set -u
T=$1 V=$2; export PYTHONPATH=$3; L=$4/t${T}_v$V; J=${5:-4}; mkdir -p $L; cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=$T ENOMOTO_MIP_SUBCOMPACT=$V ENOMOTO_MIP_SUBCOMPACT_LOG=1 ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1 L
one() {
  n=$1; shift; python3 "$@" > $L/$n.log 2> $L/$n.err; rc=$?
  echo "$n rc=$rc 詰めた $(grep -c '^SUBCOMPACT:' $L/$n.err) 照合ok $(grep -c 'CHECK: ok' $L/$n.err) BAD $(grep -c 'CHECK: BAD' $L/$n.err) panic $(grep -c panicked $L/$n.err) | $(tail -1 $L/$n.log)"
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
X
