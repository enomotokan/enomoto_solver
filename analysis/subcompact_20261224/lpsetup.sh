#!/bin/bash
# LP 1 回ごとの準備・後始末の手間 (README 1.1 節): サブ MIP を書き出した MPS を単独の問題として解き、XPROF の区間と、gdb の停止点で LP の回数を取る。
# bash lpsetup.sh <絶対パスの mps> <ノード上限> <打ち切り値> <SUBCOMPACT 0|1> <python/ の置き場> <出力の置き場>
# README の 2 本: turia (ノード 60・打ち切り 5.6e1)、neos-933966 (ノード 200・打ち切り 3.828404e4)。書き出しは ENOMOTO_MIP_SUBMIP_DUMP=<置き場の接頭辞> (外側の走りで付ける)
set -u
O=$6; mkdir -p $O; R=$(cd "$(dirname "$0")/../.." && pwd); SO=$5/enomoto_solver/_core.so; cd /
# 入れ子の RENS も同じスレッドで解かせる (別スレッドだと、親の待ちが XPROF の between に入り、中身は見えない)
E="PYTHONPATH=$5 OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_DEBUG_AS_SUBMIP=1 ENOMOTO_MIP_NODE_LIMIT=$2 ENOMOTO_MIP_CUTOFF=$3 ENOMOTO_MIP_SUBCOMPACT=$4 ENOMOTO_MIP_RENS_RESUME=0 ENOMOTO_MIP_RENS_MORE_NODES_REAL=0"
C="python3 $R/scripts/run_miplib_benchmark.py --worker-ours $1 --time-limit 60 --threads 1"
env $E ENOMOTO_MIP_XPROF=1 $C > $O/xprof.log 2>&1
grep "^XPROF " $O/xprof.log | sort -k3 -nr | head -30
{ echo "set pagination off"; echo "set breakpoint pending on"; echo "set confirm off"; i=1
  for s in $(nm $SO | awk '{print $3}' | grep "solve_slope_intercept_dual_implKb[01]_EB[0-9a-zA-Z]*_$" | grep "^_RINvNtNt"); do echo "break $s"; echo "ignore $i 100000000"; i=$((i+1)); done
  echo run; echo "info breakpoints"; } > $O/count.gdb
env $E gdb -q -batch -x $O/count.gdb --args $C > $O/count.log 2>&1
grep "already hit" $O/count.log
