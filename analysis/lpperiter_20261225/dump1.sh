#!/bin/bash
# rootlp_iter_20261211/dump.sh と同じだが、最初の主の根の LP を書いたらすぐ止める。前の形は、書き出した後に not_solved で返って前処理を弱めた
# 解き直しに入る問題で、2 回目以降の LP (行の多い別の LP) がファイルを上書きする (rail01・supportcase10・cygnet など)。
# 出力の置き場は、その問題の古いログのない所にする (古い行を拾って始めに止めてしまう)。
# 使い方 (作業木の根から): bash dump1.sh <出力の置き場> 問題 ...
set -u
D=$1; shift; mkdir -p $D
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1
for p in "$@"; do
  f=$(python3 -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$p', Path('.miplib_cache')))")
  t0=$(date +%s)
  ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_ROOTLP_SIMPLEX_DIAG=$D/$p ENOMOTO_MIP_ROOTLP_DUMP_ONLY=1 \
    python3 scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 1800 --threads 1 > $D/${p}_dump.out 2> $D/${p}_dump.log &
  w=$!
  while kill -0 $w 2>/dev/null && ! grep -q '^ROOTLP_SIMPLEX' $D/${p}_dump.log && [ $(( $(date +%s)-t0 )) -lt 900 ]; do sleep 0.05; done
  kill -9 $w 2>/dev/null; wait $w 2>/dev/null
  echo "$p $(( $(date +%s)-t0 ))s $(grep -h '^ROOTLP_SIMPLEX' $D/${p}_dump.log | head -1 | cut -c1-200) / $(sed -n 1,3p $D/$p.mps 2>/dev/null | head -c 60 | tr '\n' ' ')"
done
