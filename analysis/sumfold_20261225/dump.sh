#!/bin/bash
# 畳んだ問題を書き出す: dump.sh パッケージの置き場 元の MPS (.mps.gz) の置き場 書き出しの置き場 問題名
# 既に .cnt があれば飛ばす。元の MPS は https://miplib.zib.de/WebData/instances/<名前>.mps.gz
R=$(cd "$(dirname "$0")/../.." && pwd); mkdir -p "$3"; [ -s "$3/$4.cnt" ] && exit
cd /; OPENBLAS_NUM_THREADS=1 PYTHONPATH=$1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_SUMFOLD_DUMP=$3/$4 timeout 900 python3 $R/scripts/run_miplib_benchmark.py --worker-ours $2/$4.mps.gz --time-limit 300 --threads 1 2>&1 | grep "SUMFOLD\|panick\|rror" > $3/$4.tmp; mv $3/$4.tmp $3/$4.cnt
