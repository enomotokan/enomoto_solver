#!/bin/bash
# neos-3046615-murg の当方 (1T/4T)・手元の HiGHS 1.15.1・SCIP の比べ。リポジトリの根から: bash analysis/deep_murg_20261203/run.sh 秒
# ログは analysis/deep_murg_20261203/logs/ (当方は ENOMOTO_MIP_LOG=1 の標準エラー)。
set -u
cd "$(dirname "$0")/../.."
TL=${1:-300}
M=.miplib_cache/neos-3046615-murg.mps
L=analysis/deep_murg_20261203/logs
for th in 1 4; do
  env -i PATH="$PATH" HOME="$HOME" ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours $M --time-limit $TL --threads $th > $L/ours_t$th.json 2> $L/ours_t$th.log
  tail -1 $L/ours_t$th.json
done
python scripts/run_miplib_benchmark.py --worker-highs $M --time-limit $TL --threads 1 > $L/highs_t1.json 2> $L/highs_t1.log; tail -1 $L/highs_t1.json
python scripts/run_miplib_benchmark.py --worker-scip $M --time-limit $TL --threads 1 > $L/scip_t1.json 2> $L/scip_t1.log; tail -1 $L/scip_t1.json
