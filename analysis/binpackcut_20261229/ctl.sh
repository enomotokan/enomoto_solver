#!/bin/bash
# bppc4-08 の壊し型の対照: 元の問題に h ≤ 52 を足した問題 (.miplib_cache/bppc4-08-h52.mps。BOUNDS の先頭に " UP bnd h 52" を 1 行足しただけ) を、
# 今の既定 (診断なし) と HiGHS で 300 秒まで解き、実行不能と示せるか。直列
cd "$(dirname "$0")"; W=$PWD/../rel240g_20261228/worker.py; M=$PWD/../../.miplib_cache; mkdir -p ctl
export PYTHONPATH=$PWD/../../python:${HIGHSPY:-} OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REORDER=0
# HIGHSPY=highspy を入れた場所。済んだものは飛ばす
for t in 1 4; do for w in ours highs; do [ -s ctl/h52-$w-$t.txt ] && continue
  python3 $W $w $M/bppc4-08-h52.mps 300 $t 1e-4 2>&1 | grep -E "^\{|MIP: DW" | cut -c1-600 > ctl/h52-$w-$t.txt; echo $w $t; done; done
echo 対照済み
