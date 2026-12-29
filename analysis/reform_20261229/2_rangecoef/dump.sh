#!/bin/bash
# 前処理の後の問題を書き出す: RC_PY=置き場 bash dump.sh 問題 出力の置き場
R=$(cd "$(dirname "$0")/../../.." && pwd); cd /
PYTHONPATH=${RC_PY:-$R/python} LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=$2/$1.mps ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=2 \
  python3 $R/analysis/rel240g_20261228/worker.py ours $R/.miplib_cache/$1.mps 120 1 1e-4 > /dev/null 2>&1
