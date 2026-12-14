#!/bin/bash
# 根の LP (MIP の前処理・LP プロービングの後、最初の根の LP の直前、整数性なし) を書き出す。
# 使い方 (作業木の根から): bash analysis/rootlp_iter_20261211/dump.sh <出力の置き場> 問題 ...
# 1 スレッド・種 1。`<置き場>/<問題>.mps` と `.bas` (空の基底) を書き、ログを `<置き場>/<問題>_dump.log` に。
set -u
D=$1; shift; mkdir -p $D
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1
for p in "$@"; do
  f=$(python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$p', Path('.miplib_cache')))")
  t0=$(date +%s)
  ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_ROOTLP_SIMPLEX_DIAG=$D/$p ENOMOTO_MIP_ROOTLP_DUMP_ONLY=1 \
    timeout 2400 python scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 1800 --threads 1 > $D/${p}_dump.out 2> $D/${p}_dump.log
  echo "$p rc=$? $(( $(date +%s)-t0 ))s $(grep -h '^ROOTLP_SIMPLEX' $D/${p}_dump.log | cut -c1-200)"
done
