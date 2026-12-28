#!/bin/bash
# 行 V429+V430+V431 ≥ 1 を足す・足さないで、300 秒の最後の界と暫定解: bash long.sh <当方の版> <元の並べ替え> <足した並べ替え>  (3 本並列、界だけ)
export W=$1 P0=$2 P1=$3; cd "$(dirname "$0")"; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat dwsroot long\n" $$ > $ME
one() { k=$1; q=$2; d=$P0; [ $k = 1 ] && d=$P1; o=logs/l_${k}_q$q.log; [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 timeout 500 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $(realpath $d/dws008-01_q$q.mps) --time-limit 300 --threads 1 > $o 2>&1; gzip -f $o; }; }; export -f one
for q in 0 1 2 3 4; do echo 0 $q; echo 1 $q; done | xargs -P 3 -L 1 bash -c 'one $0 $1'
for k in 0 1; do for q in 0 1 2 3 4; do echo "$k q$q $(zcat logs/l_${k}_q$q.log.gz | tail -1 | cut -c1-260)"; done; done; rm -f $ME
