#!/bin/bash
# gen.sh 問題 葉の数 置き場: 葉を k 個にした根の LP を書き出し、vpc.py でカットを作る (接頭辞は 問題@葉の数)
D=$(cd "$(dirname "$0")" && pwd); p=$1; k=$2; O=$3/$p@$k; cd /
env PYTHONPATH=$D/../../python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_DISJLEAF=$k ENOMOTO_MIP_DISJLEAF_DUMP=$O python3 $D/../rel240g_20261228/worker.py ours $D/../../.miplib_cache/$p.mps 200 1 1e-4 > $O.log 2>&1
OPENBLAS_NUM_THREADS=1 timeout ${VTL:-900} python3 $D/vpc.py $O own $O --secs=${VSECS:-120} > $O.vpc 2>&1 || echo "$p $k 失敗/時間切れ $(tail -1 $O.vpc | cut -c1-200)"
grep '段目' $O.vpc | sed "s/^/$p $k: /"
