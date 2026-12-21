#!/bin/bash
# neos-3083784-nive の 4T の再現 (2026-12-21、HEAD5 の依頼): 種ごとに worker-ours で解き、結果の JSON と標準エラーを残す。
# リポジトリの根から: SEEDS="1 2" TL=300 TAG=d EXTRA="ENOMOTO_MIP_LOG=1" bash analysis/slow_coll_20261219/nive/rep.sh
# 出力は analysis/slow_coll_20261219/nive/runs/<TAG>_s<種>.{out,err} (コミットしない)。MPS は MPS=<道> で渡す。
set -u
cd "$(dirname "$0")/../../.."
O=analysis/slow_coll_20261219/nive/runs
mkdir -p $O
MPS=${MPS:-.miplib_cache/neos-3083784-nive.mps}
for s in ${SEEDS:-1 2 3 4 5 6}; do
  env OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD/python ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_TRACE_INC=1 ${EXTRA:-} \
    python3 scripts/run_miplib_benchmark.py --worker-ours $MPS --time-limit ${TL:-300} --threads 4 > $O/${TAG:-d}_s$s.out 2> $O/${TAG:-d}_s$s.err
  echo "s$s $(grep '^{' $O/${TAG:-d}_s$s.out | tail -1 | cut -c1-200)"
done
echo all-done
