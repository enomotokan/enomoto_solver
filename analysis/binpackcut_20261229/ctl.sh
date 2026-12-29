#!/bin/bash
# bppc4-08 の壊し型の対照: 元の問題に h ≤ 52 を足した問題 (.miplib_cache/bppc4-08-h52.mps、BOUNDS の先頭に 1 行足しただけ) を今の既定で解き、実行不能と示せるか。直列
cd "$(dirname "$0")"; while pgrep -f "next.sh" >/dev/null; do sleep 3; done
for i in 1 2 3; do python3 run.py destr_d_serial$i 1d 1 600 bppc4-08 ENOMOTO_T_MIP_PACKCUT_CUT=52; done
W=../rel240g_20261228/worker.py; M=$PWD/../../.miplib_cache; mkdir -p ctl
export PYTHONPATH=$PWD/../../python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REORDER=0
for t in 1 4; do for w in ours highs; do for p in bppc4-08-h52 bppc4-08; do
  python3 $W $w $M/$p.mps 300 $t 1e-4 2>&1 | grep -E "^\{|MIP: DW" | cut -c1-600 > ctl/$p-$w-$t.txt; echo $p $w $t; done; done; done
echo 対照済み
