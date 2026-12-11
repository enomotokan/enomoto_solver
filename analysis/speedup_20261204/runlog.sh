#!/bin/bash
# 代表の問題を 1T・4T・種 1・600 秒でログつきで回す (1 本ずつ順に): bash analysis/speedup_20261204/runlog.sh 問題...
# ログは analysis/speedup_20261204/logs/問題_tN.log (標準エラー)、結果の 1 行は 同名の .out (標準出力)
cd "$(dirname "$0")/../.."
for p in "$@"; do for th in 1 4; do
  env $(env | grep -o '^ENOMOTO_[A-Z0-9_]*' | sed 's/^/-u /') ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 600 --threads $th \
    > analysis/speedup_20261204/logs/${p}_t$th.out 2> analysis/speedup_20261204/logs/${p}_t$th.log
done; done
