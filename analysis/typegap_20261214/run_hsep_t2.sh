#!/bin/bash
# T2 の 2 問 (sprint02・sing326) で HiGHS の族を 1 つずつ切った根 (ノード 1、300 秒、1T)。hsep.patch を当てた highspy の venv で回す。
# 使い方: bash run_hsep_t2.sh <venv の python>
PY=$1; cd "$(dirname "$0")"
for p in nursesched-sprint02 sing326; do
  for off in "" tab path impl clique modk; do
    HSEP_ROOT=1 HIGHS_SEP_OFF=$off $PY hsep.py $p root_${off:-def} 300 | tail -1 | cut -c1-300
  done
done
