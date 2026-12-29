#!/bin/bash
# 打ち切りで終わった求解の解き直し (RETRY_EXTSTOP の対象) の数え。P58、種 1、60 秒、既定 (切) のまま: bash rx.sh <版> (1T は 4 並列、4T は 2 並列。秒は比べない)
export V=$1; cd "$(dirname "$0")"; mkdir -p logs/rx; ME=$(git rev-parse --absolute-git-dir)/measuring; [ -e $ME ] && exit 1; echo "pid $$
what lpstall rx" > $ME; trap 'rm -f $ME' EXIT
one() { o=logs/rx/$2_t$1.log; [ -s $o.gz ] && return; env PYTHONPATH=$V/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$1 ENOMOTO_MIP_LOG=1 ENOMOTO_DIAG_RETRYEXT=1 ENOMOTO_T_MIP_SEED=1 timeout 200 python3 $V/scripts/run_miplib_benchmark.py --worker-ours ../../.miplib_cache/$2.mps --time-limit 60 --threads $1 2>&1 | grep -E "^RETRYEXT|^\{|^MIP: OVERRUN3: dual" > $o; gzip -f $o; }; export -f one
P=$(python3 -c "import json;print(*json.load(open('../ticksec_20261225/p58.json')),sep='\n')")
echo "$P" | xargs -P 4 -I{} bash -c 'one 1 {}'; echo "$P" | xargs -P 2 -I{} bash -c 'one 4 {}'
