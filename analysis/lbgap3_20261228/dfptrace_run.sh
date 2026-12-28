#!/bin/bash
# 上限をゆるめて当たりの位置を記録する (札 ft、手間 2000 × (非零 + 列)、上限 3e9、0 対でもやめない)
cd /home/user/enomoto_solver
o=$(dirname $0)/dfptrace_raw; mkdir -p $o
for p in $(cat $(dirname $0)/dfptrace_list.txt); do
 [ -s $o/$p.txt ] && continue
 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_DFPROBE=ft ENOMOTO_T_MIP_DFPROBE_WORK=2000 ENOMOTO_T_MIP_DFPROBE_WORKMAX=3e9 ENOMOTO_T_MIP_DFPROBE_BARREN=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=python timeout 150 python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 30 --threads 1 2>&1 | grep -E "DFPROBE|PRELCG round 1|other" | grep -v "^{" > $o/$p.txt
 echo "$p $(grep -c 'T: pair' $o/$p.txt)"
done
