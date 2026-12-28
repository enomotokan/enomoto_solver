#!/bin/bash
# 木の本体のノードの LP: 当方 (既定・計数) と HiGHS (NLP の行) を 1T・120 秒・直列で。bash main12.sh <当方の版の木> <hd2n>
cd "$(dirname "$0")"; W=$1; H=$2; C=../../.miplib_cache; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat nodelpiter main12\n" $$ > $ME; mkdir -p logs_m
for p in 30n20b8 roll3000 qiu neos-911970 timtab1 blp-ar98 ns1830653 rococoC10-001000 supportcase33 satellites2-60-fs map10 bnatt400; do
  o=logs_m/${p}_ours.log; [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODELP_DIAG=1 timeout 200 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $C/$p.mps --time-limit 120 --threads 1 > $o 2>&1; gzip $o; }
  o=logs_m/${p}_highs.log; [ -s $o.gz ] || { HIGHS_NODELP=1 timeout 200 $H $C/$p.mps time_limit=120 mip_rel_gap=0 > $o 2>&1; gzip $o; }
done; rm -f $ME; echo MAIN12_DONE
