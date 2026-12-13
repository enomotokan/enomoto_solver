#!/bin/bash
# 命令数 (Ir) の比べ: ir.sh <作業木> <問題> <ノード上限> <出力の前置き>
# valgrind の cachegrind (キャッシュの模擬なし) で 1T・種 1・ENOMOTO_ の環境変数なしで解く。
WT=$1; P=$2; N=$3; OUT=$4
MPS=$(cd $WT && python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$P', Path('.miplib_cache')))")
env $(env | grep -o '^ENOMOTO_[^=]*' | sed 's/^/-u /') ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$WT/python \
  valgrind --tool=cachegrind --cache-sim=no --cachegrind-out-file=$OUT.cgo python /home/user/enomoto_solver/analysis/copyaudit_20261213/ir_run.py "$MPS" $N 1 2> $OUT.vg.log | grep '^{' | tail -1 > $OUT.json
echo "$P $(basename $WT) $(grep -o 'I *refs: *[0-9,]*' $OUT.vg.log | tr -d ', ' | cut -d: -f2) $(cat $OUT.json)"
