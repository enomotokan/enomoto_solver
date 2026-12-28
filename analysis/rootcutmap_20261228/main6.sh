#!/bin/bash
# 本体の根の界 (それぞれ自分の前処理、1T・ノード 1・180 秒、3 本並列。界だけを見る)。bash main6.sh <当方の版> <hd3> <並べ替えの置き場>
cd "$(dirname "$0")"; export W=$1 H=$2 O=$3; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat rootcutmap main6\n" $$ > $ME; mkdir -p logs_m
one() { p=$1; f=$2; t=$3; m=$O/${p}_$f.mps; [ $f = q0 ] && m=../../.miplib_cache/$p.mps; o=logs_m/${p}_${f}_$t.log; [ -s $o.gz ] && return
  case $t in highs) HSEP_LOG=1 timeout 400 $H $m time_limit=180 mip_max_nodes=1 > $o 2>&1;; *) v=A=1; [ $t = vbimpl ] && v=ENOMOTO_MIP_VB_IMPL=1; [ $t = noib ] && v=ENOMOTO_MIP_NO_IMPLBD_CONT=1
    env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_SEPPROF=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 $v timeout 400 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $(realpath $m) --time-limit 180 --threads 1 > $o 2>&1;; esac; gzip $o; }
export -f one
for f in q0 q1 q2; do for p in b1c1s1 dws008-01 cost266-UUE rmatr200-p5 map10 map16715-04; do for t in def vbimpl highs; do echo $p $f $t; done; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1 $2'
rm -f $ME; echo MAIN6_DONE
