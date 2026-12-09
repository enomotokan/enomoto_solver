#!/bin/bash
# 腕ごとに本当の 4T の fuzz (mip_fuzz_vs_highs 300 問) を 1 本ずつ、順に回す。
# リポジトリの根から: bash analysis/proofinfer_20261208/fuzz_arms.sh
# ログは analysis/proofinfer_20261208/fuzz_logs/<腕>.log
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
L=analysis/proofinfer_20261208/fuzz_logs; mkdir -p $L
B="ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_REL_GAP=1e-9"
run() {
  name=$1; shift
  echo "== $name: $*"
  env $B "$@" python3 scripts/mip_fuzz_vs_highs.py 300 0 > $L/$name.log 2>&1; echo "rc=$?"; tail -1 $L/$name.log
}
run def
run tpool ENOMOTO_MIP_TPOOL=1
run lift ENOMOTO_MIP_LIFTEXPL=tlc
run clsimp ENOMOTO_MIP_CLSIMP=1
run scceq ENOMOTO_MIP_SCCEQ=1
run linlearn ENOMOTO_MIP_LINLEARN=1o
run all ENOMOTO_MIP_TPOOL=1 ENOMOTO_MIP_LIFTEXPL=tlc ENOMOTO_MIP_CLSIMP=1 ENOMOTO_MIP_SCCEQ=1 ENOMOTO_MIP_LINLEARN=1o
