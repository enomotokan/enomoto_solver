#!/bin/bash
# 前処理の後の問題を書き出す: bash pre.sh 出力の置き場 並列数 (cand.txt の問題)。ログは <問題>.log
D=$(cd "$(dirname "$0")" && pwd); R=$D/../../..; O=$1; mkdir -p $O; cd /
one(){ [ -s $O/$1.mps ] && return; PYTHONPATH=${IB_PY:-$R/python} LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=$O/$1.mps ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=2 ENOMOTO_MIP_LOG=1 timeout 300 python3 $R/analysis/rel240g_20261228/worker.py ours $R/.miplib_cache/$1.mps 120 1 1e-4 > $O/$1.log 2>&1; }
export -f one; export O R; xargs -P $2 -I{} bash -c 'one {}' < $D/cand.txt; ls $O/*.mps | wc -l
