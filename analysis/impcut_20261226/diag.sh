#!/bin/bash
# impcut の診断を 3 本並べて回す (手間は ticks で比べるので並べてよい)。bash diag.sh <作業木> <出力> <問題,...> <腕,...> [追加の環境変数]
# 途中から回せる (IMPCUT: end か start のある記録は飛ばす)
W=$1; O=$2; mkdir -p $O; M=$(git -C $(dirname $0) rev-parse --show-toplevel)/.miplib_cache
one(){ f=$3/$1.$2.txt; [ -s $f ] && return
  env $4 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$W/python ENOMOTO_MIP_IMPCUT_DIAG=$2 timeout 900 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $M/$1.mps --time-limit 600 --threads 1 2>&1 | grep -aE 'IMPCUT|panick|"status"' > $f.tmp; mv $f.tmp $f; echo "$1 $2 $(grep -a 'IMPCUT: end' $f | cut -c1-260)"; }
export -f one; export W M
for p in ${3//,/ }; do for a in ${4//,/ }; do echo $p $a; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1 '$O' "'"${5:-A=1}"'"'
