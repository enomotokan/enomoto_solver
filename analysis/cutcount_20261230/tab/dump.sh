#!/bin/bash
# 根の 2 点の LP と候補を書き出す: bash dump.sh 置き場 並列数 秒 < 問題の名前 (1T・種 1・成分分けなし・節点 1)
export O=$1 T=$3 R=$(cd "$(dirname "$0")/../../.." && pwd); mkdir -p $O; cd /
one(){ [ -e $O/$1.log ] && return; PYTHONPATH=${PYD:-$R/python} OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_TABSTR_DUMP=$O/$1@ timeout $((T+60)) python3 $R/analysis/rel240g_20261228/worker.py ours $R/.miplib_cache/$1.mps $T 1 1e-4 > $O/$1.log 2>&1; }
export -f one; xargs -P $2 -I{} bash -c 'one {}'
