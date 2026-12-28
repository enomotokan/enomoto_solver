#!/bin/bash
# 途中の切り替え (LPSCALE_MID=s) が起きる回数の数え: 「重い」の線を越えた 31 問 × 元の並び・並べ替え 1・2、1T 60 秒、3 並列 (秒は比べない): bash midcnt.sh <版>
export V=$1 T=$(mktemp -d); cd "$(dirname "$0")"; mkdir -p logs/midcnt; ME=$(git rev-parse --git-dir)/measuring; [ -e $ME ] && exit 1; echo "pid $$ lpstall midcnt" > $ME
one() { p=$1 q=$2; m=$PWD/../../.miplib_cache/$p.mps; [ $q != 0 ] && { python3 -I ../frac_20261226/permute_mps.py $m $T/${p}_$q.mps $q > /dev/null; m=$T/${p}_$q.mps; }
  env PYTHONPATH=$V/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REORDER=0 ENOMOTO_DIAG_LPLONG=1 ENOMOTO_MIP_LPSCALE_LOG=1 ENOMOTO_MIP_LPSCALE_MID=s ENOMOTO_T_MIP_SEED=1 timeout 200 python3 $V/scripts/run_miplib_benchmark.py --worker-ours $m --time-limit 60 --threads 1 2>&1 | grep -E "^LPSCALE|^\{" | gzip > logs/midcnt/${p}_$q.log.gz; rm -f $T/${p}_$q.mps; }; export -f one
for q in 0 1 2; do for f in logs/cnt/*.gz; do zcat $f | grep -q "^LPSCALE: heavy" && echo $(basename $f .log.gz) $q; done; done | xargs -P 3 -L1 bash -c 'one $0 $1'; rm -f $ME; rmdir $T
for f in logs/midcnt/*.gz; do echo "$(basename $f .log.gz) 重い $(zcat $f | grep -c '^LPSCALE: heavy') $(zcat $f | grep '^LPSCALE_MID')"; done > midcnt.txt
