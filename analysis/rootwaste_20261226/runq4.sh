#!/bin/bash
# 根の LP の重い問題で、1T の根の LP を 既定 (交互)・尺度つきだけ (G5SEQ_SCALE=f)・尺度なしだけ (G5SEQ=0) で解く (rlp.py、根の LP まで)。
# 片側だけの 2 本は ENOMOTO_DEBUG_EXT_ITERLOG で反復ごとの主の実行不能の数を残す (解き方は変えない)。使い方: bash runq4.sh 問題...
cd "$(dirname "$0")"; M=/home/user/enomoto_solver
for p in "$@"; do
  pkill -f "run_miplib_benchmark.py --worker"; timeout 1000 python3 rlp.py $M $p 900 sd_def ENOMOTO_DEBUG_RACE=1
  pkill -f "run_miplib_benchmark.py --worker"; timeout 1000 python3 rlp.py $M $p 900 sd_scalef ENOMOTO_MIP_G5SEQ_SCALE=f ENOMOTO_DEBUG_RACE=1 ENOMOTO_DEBUG_EXT_ITERLOG=1
  pkill -f "run_miplib_benchmark.py --worker"; timeout 1000 python3 rlp.py $M $p 900 sd_g5off ENOMOTO_MIP_G5SEQ=0 ENOMOTO_DEBUG_EXT_ITERLOG=1
done
