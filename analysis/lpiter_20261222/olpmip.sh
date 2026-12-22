#!/bin/bash
# MIP の根の LP (前処理・LP プロービングの後、カットの前) を、MIP の中と同じ二段解法 (1 スレッドのプール、基底なし) で解く
# (`ENOMOTO_MIP_ROOTLP_SIMPLEX_DIAG`)。使い方 (作業木の根から): bash olpmip.sh <問題> <ラベル> [K=V ...]
# 出力: `<問題> <ラベル> ROOTLP_SIMPLEX {...}` の 1 行。ログは scratchpad の lpdump/<問題>_<ラベル>.log
set -u
p=$1; lab=$2; shift 2
D=${LPD:-/tmp/lpiter}; mkdir -p $D
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
for kv in "$@"; do export "$kv"; done
export OPENBLAS_NUM_THREADS=1
f=$(python3 -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$p', Path('.miplib_cache')))")
ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_ROOTLP_SIMPLEX_DIAG=$D/${p}_$lab \
  timeout 1200 python3 scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 900 --threads 1 > /dev/null 2> $D/${p}_$lab.log
echo "$p $lab $(grep -h '^ROOTLP_SIMPLEX' $D/${p}_$lab.log | tail -1 | cut -c1-300)"
