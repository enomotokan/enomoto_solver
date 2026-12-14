#!/bin/bash
# CUTPIPE (a) の根だけの比べ: cp_root.sh <作業木> <スレッド数> <出力ディレクトリ> <問題...>
# 問題ごとに ENOMOTO_MIP_CUTPIPE = 0 (既定) → a → r の順でノード上限 1・種 1 で解き、FACETIME (周・分離・LP の秒) と MIP_LOG を残す。
WT=$1; TH=$2; OUT=$3; shift 3
mkdir -p $OUT
for P in "$@"; do
  MPS=$(cd $WT && python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$P', Path('.miplib_cache')))")
  for V in 0 a r; do
    (cd $WT && env $(env | grep -o '^ENOMOTO_[^=]*' | sed 's/^/-u /') ENOMOTO_MIP_CUTPIPE=$V ENOMOTO_MIP_DEBUG_FACETIME=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=$TH \
      ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$WT/python \
      timeout 900 python /home/user/enomoto_solver/analysis/copyaudit_20261213/ir_run.py "$MPS" 1 $TH > $OUT/${P}_t${TH}_$V.log 2>&1)
  done
done
