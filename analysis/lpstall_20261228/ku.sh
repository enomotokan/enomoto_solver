#!/bin/bash
# 根だけ (1T、300 秒) を DUAL_RANGE_CHECK=<値>・種で: bash ku.sh <版> <問題> <値> <種>
env PYTHONPATH=$1/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_LPSCALE_LOG=2 ENOMOTO_DIAG_LPLONG=1 ENOMOTO_T_DUAL_RANGE_CHECK=$3 ENOMOTO_T_MIP_SEED=$4 ENOMOTO_MIP_NODE_LIMIT=1 timeout 420 python3 $1/scripts/run_miplib_benchmark.py --worker-ours ../../.miplib_cache/$2.mps --time-limit 300 --threads 1 2>&1 | gzip > logs/ku_$2_rc$3_s$4.log.gz
