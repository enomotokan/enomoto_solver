#!/bin/bash
# 根のカットの差は暫定解の差だけか: 当方に HiGHS の暫定解の値を打ち切り値で渡し、根の界を見る (hp、1T)。bash rootcut.sh <版の木> <置き場>
cd "$(dirname "$0")"; W=$1; O=$2; mkdir -p logs_r
for pc in map14860-20:-903.5 map18:-846.5; do p=${pc%%:*}; for f in hp hp_q1 hp_q2; do o=logs_r/${p}_$f.log
  [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_CUTOFF=${pc##*:} ENOMOTO_MIP_NODE_LIMIT=1 timeout 200 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $O/$p/$f.mps --time-limit 100 --threads 1 > $o 2>&1; gzip $o; }
  echo "$p $f $(zcat $o.gz | grep -oE 'cut loop done.*' | cut -c1-150) $(zcat $o.gz | grep -oE '"root_bound": [-0-9.]+' )"; done; done
