#!/bin/bash
# MIP の根の LP の経路の切り分け: 1 スレッド・種 1 で MIP を解き、根の LP の行 (反復・秒) を拾う。
# 使い方 (作業木の根から): bash analysis/rootlp_iter_20261211/mipath.sh <ログの置き場> <秒> <名札> 問題 ... -- [環境変数=値 ...]
D=$1; T=$2; TAG=$3; shift 3
P=(); while [ $# -gt 0 ] && [ "$1" != "--" ]; do P+=("$1"); shift; done; [ "${1:-}" = "--" ] && shift
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
for kv in "$@"; do export "$kv"; done
export OPENBLAS_NUM_THREADS=1
mkdir -p $D
for p in "${P[@]}"; do
  ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 timeout $((T + 300)) python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit $T --threads 1 2> $D/${p}_$TAG.log >/dev/null
  echo "$p $TAG: $(grep -hE 'MIP: root LP -?[0-9]|root LP stopped|ROOTLCG l: in the root LP' $D/${p}_$TAG.log | cut -c1-110 | tr '\n' ' ')"
done
