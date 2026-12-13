#!/bin/bash
# CUTPIPE 0 番: 根のカットの周の段ごとの時間を測る。sep0.sh <作業木> <スレッド数> <出力の前置き> <問題...>
# ノード上限 1 (根で止める)、種 1、ENOMOTO_ の環境変数は外して SEPPROF・FACETIME・CUTSEL_PROBE の診断と MIP_LOG だけ付ける。1 問ずつ 900 秒で打ち切る。
WT=$1; TH=$2; OUT=$3; shift 3
mkdir -p $OUT
for P in "$@"; do
  MPS=$(cd $WT && python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$P', Path('.miplib_cache')))")
  (cd $WT && env $(env | grep -o '^ENOMOTO_[^=]*' | sed 's/^/-u /') ENOMOTO_MIP_DEBUG_SEPPROF=1 ENOMOTO_MIP_DEBUG_FACETIME=1 ENOMOTO_MIP_DEBUG_CUTSEL_PROBE=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=$TH \
    ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$WT/python \
    timeout 900 python /home/user/enomoto_solver/analysis/copyaudit_20261213/ir_run.py "$MPS" 1 $TH > $OUT/${P}_t$TH.log 2>&1)
done
