#!/bin/bash
# bash run.sh <当方の版> 問題 …  (3 本並列、1T・300 秒)
export W=$1; shift; cd "$(dirname "$0")"; mkdir -p logs; export C=$(realpath ../../.miplib_cache); ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat nodegain\n" $$ > $ME
one() { s=$1; p=$2; o=logs/${s}_$p.log; [ -s $o.gz ] && return
if [ $s = h ]; then timeout 500 python3 hrun.py $C/$p.mps 300 > $o 2>&1; else env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 timeout 500 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $C/$p.mps --time-limit 300 --threads 1 2>&1 | grep -E "^MIP: +[0-9.]+s nodes|cut loop done|^\{|WARNING" > $o; fi; gzip -f $o; }; export -f one
for p in "$@"; do echo o $p; echo h $p; done | xargs -P 3 -L 1 bash -c 'one $0 $1'; rm -f $ME
