#!/bin/bash
# 300 秒 1T の最後の界: bash long.sh <当方の版> <並べ替えの置き場> 腕:問題:環境変数,… …  (腕 H = 素の HiGHS。3 本並列、界だけ。当方は REORDER=0)
export W=$1 P=$2; shift 2; cd "$(dirname "$0")"; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat rootpair long\n" $$ > $ME
one() { IFS=: read k p v <<< "$1"; q=$2; o=logs/l_${k}_${p}_q$q.log; [ -s $o.gz ] && return; f=$(realpath $P/${p}_q$q.mps)
if [ $k = H ]; then python3 hlong.py $f > $o 2>&1; else env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_REORDER=0 ${v//,/ } timeout 500 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 300 --threads 1 > $o 2>&1; fi; gzip -f $o; }; export -f one
for q in 0 1 2 3 4; do for a in "$@"; do echo $a $q; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1'
for a in "$@"; do IFS=: read k p v <<< "$a"; for q in 0 1 2 3 4; do echo "$k $p q$q $(zcat logs/l_${k}_${p}_q$q.log.gz | tail -1 | cut -c1-230)"; done; done; rm -f $ME
