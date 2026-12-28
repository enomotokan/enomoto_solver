#!/bin/bash
# 当方の dws008-01 の根を並び 5 通りで: bash ours.sh <当方の版> <並べ替えの置き場> 札:環境変数,環境変数 …  (3 本並列、界だけ)
: ${QS:=0 1 2 3 4}; export W=$1 P=$2; shift 2; cd "$(dirname "$0")"; mkdir -p logs; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat dwsroot ours\n" $$ > $ME
one() { q=$1; t=${2%%:*}; v=${2#*:}; o=logs/o_${t}_q$q.log; [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_SEPPROF=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 ${v//,/ } timeout 300 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $(realpath $P/dws008-01_q$q.mps) --time-limit 150 --threads 1 > $o 2>&1; gzip $o; }; }; export -f one
for a in "$@"; do for q in $QS; do echo $q $a; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1'
for a in "$@"; do t=${a%%:*}; echo "$t $(for q in $QS; do zcat logs/o_${t}_q$q.log.gz | grep -oE 'cut loop done.*' | tail -1 | grep -oE '[0-9.e]+$'; done | awk '{s+=$1; printf "%.0f ",$1} END{printf "平均 %.0f",s/NR}')"; done; rm -f $ME
