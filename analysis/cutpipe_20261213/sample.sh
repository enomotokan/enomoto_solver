#!/bin/bash
# gdb で主の流れのスタックを抜き取る: sample.sh <問題> <スレッド数> <出力> [間隔秒]
# 作業木 /home/user/es_cp の行情報つきビルド (python_dbg) を使い、ノード上限 1 (根で止める)・種 1。
P=$1; TH=$2; OUT=$3; IV=${4:-0.25}
WT=/home/user/es_cp
MPS=$(cd $WT && python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$P', Path('.miplib_cache')))")
cd $WT
env $(env | grep -o '^ENOMOTO_[^=]*' | sed 's/^/-u /') ENOMOTO_MIP_DEBUG_FACETIME=1 ENOMOTO_MIP_THREADS=$TH ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$WT/python_dbg \
  python /home/user/enomoto_solver/analysis/copyaudit_20261213/ir_run.py "$MPS" 1 $TH > $OUT.log 2>&1 &
PID=$!
: > $OUT.stacks
while kill -0 $PID 2>/dev/null; do
  gdb -q -batch -p $PID -ex "thread apply all bt 80" 2>/dev/null | grep -E "^(#|Thread)" >> $OUT.stacks
  echo "----" >> $OUT.stacks
  sleep $IV
done
wait $PID
