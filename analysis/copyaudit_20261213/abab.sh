#!/bin/bash
# 時間の比べ: 直す前 (es_rel240b) と直した版 (es_caF) を問題ごとに A B A B A B の順で 1T・種 1・上限 600 秒で解く。
# abab.sh <出力 jsonl> <問題...>
OUT=$1; shift
for P in "$@"; do
  MPS=$(cd /home/user/es_caF && python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$P', Path('.miplib_cache')))")
  for R in 1 2 3; do
    for W in es_rel240b es_caF; do
      J=$(cd /home/user/$W && env $(env | grep -o '^ENOMOTO_[^=]*' | sed 's/^/-u /') ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/$W/python \
        python scripts/run_miplib_benchmark.py --worker-ours "$MPS" --time-limit 600 --threads 1 2>/dev/null | grep '^{' | tail -1)
      echo "{\"problem\": \"$P\", \"wt\": \"$W\", \"rep\": $R, \"result\": $J}" >> $OUT
    done
  done
done
