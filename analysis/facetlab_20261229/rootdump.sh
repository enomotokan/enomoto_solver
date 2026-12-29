#!/bin/bash
# 既定の根のカットの後の問題・LP 解・カット入りの LP を書き出す: bash rootdump.sh 置き場 並列数 秒 < 問題の名前。版は rootdump.patch を当てた ../es_fl
export O=$1 T=$3 R=$(cd "$(dirname "$0")/../.." && pwd); mkdir -p $O; cd /
one(){ [ -e $O/$1.log ] && return; PYTHONPATH=$R/../es_fl/python LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_DUMP_ROOT_X=$O/$1@ timeout $((T+60)) python3 $R/analysis/rel240g_20261228/worker.py ours $R/.miplib_cache/$1.mps $T 1 1e-4 > $O/$1.log 2>&1
 k=$(ls $O/$1@*_x.txt 2>/dev/null | sed 's/.*@\([0-9]*\)_x.txt/\1/' | sort -n | tail -1); for f in $O/$1@*; do case $f in $O/$1@${k}_*|$O/$1@$k.mps) ;; *) rm -f $f;; esac; done; }
export -f one; xargs -P $2 -I{} bash -c 'one {}'
