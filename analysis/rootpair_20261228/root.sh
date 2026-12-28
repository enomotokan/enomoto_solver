#!/bin/bash
# 当方と HiGHS の根の終わりの値を、並びごとに: QS="0 1 …" bash root.sh <当方の版> <hd5> <並べ替えの置き場> <秒> 問題 …  (3 本並列、界だけ)
# o = 当方、h = HiGHS 再スタートなし、g = HiGHS 既定 (再スタートあり)。札をつけるとき: TAG=名前 ENVS="A=1 B=2"(当方だけ走る)
: ${QS:=0 1 2 3 4}; export W=$1 H=$2 P=$3 T=$4 TAG ENVS; shift 4; cd "$(dirname "$0")"; mkdir -p logs; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat rootpair root\n" $$ > $ME
one() { s=$1; p=$2; q=$3; o=logs/${s}${TAG}_${p}_q$q.log; [ -s $o.gz ] && return; f=$(realpath $P/${p}_q$q.mps)
if [ $s = o ]; then env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_SEPPROF=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 $ENVS timeout $((T+120)) python3 $W/scripts/run_miplib_benchmark.py --worker-ours $f --time-limit $T --threads 1 > $o 2>&1
elif [ $s = g ]; then HSEP_LOG=1 timeout $((T+120)) $H $f time_limit=$T mip_max_nodes=1 > $o 2>&1
else HSEP_LOG=1 timeout $((T+120)) $H $f time_limit=$T mip_max_nodes=1 mip_allow_restart=false > $o 2>&1; fi; gzip -f $o; }; export -f one
SS="o h g"; [ -n "$TAG" ] && SS=o; for p in "$@"; do for q in $QS; do for s in $SS; do echo $s $p $q; done; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1 $2'; rm -f $ME
