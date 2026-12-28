#!/bin/bash
# 元の問題と、行を等式に上げた問題で当方の根の界を比べる: bash eqroot.sh <当方の版> <等式の置き場> 問題 …  (3 本並列、界だけ)
export W=$1 E=$(realpath $2); shift 2; cd "$(dirname "$0")"; export C=$(realpath ../../.miplib_cache); ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat eqroot\n" $$ > $ME
one() { p=$1; k=$2; d=$C; [ $k = eq ] && d=$E; o=logs/e_${k}_$p.log; [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 timeout 200 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $d/$p.mps --time-limit 60 --threads 1 > $o 2>&1; gzip $o; }; }; export -f one
for p in "$@"; do for k in org eq; do echo $p $k; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1'
for p in "$@"; do echo "$p $(for k in org eq; do zcat logs/e_${k}_$p.log.gz | grep -oE 'cut loop done.*' | head -1 | grep -oE '[0-9.e+-]+$'; done | tr '\n' ' ')"; done; rm -f $ME
