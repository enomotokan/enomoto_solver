#!/bin/bash
# 既定と ENOMOTO_MIP_PRB_RESUME=1 の比べ: bash cmp.sh 秒 問題 ...  (4 スレッド・種 1、ログは logs/<問題>_<札>.log)
D=$(dirname "$0"); TL=$1; shift
for p in "$@"; do for v in def:ENOMOTO_MIP_DUMMY=1 res:ENOMOTO_MIP_PRB_RESUME=1; do
  t=${v%%:*}; e=${v#*:}; L=$D/logs/${p}_$t.log
  TL=$TL python3 $D/tline.py $p $L $e >/dev/null
  echo "$p $t | $(grep -oE 'Presolve: .*' $L | head -1) | probes $(grep -c 'binaries probed' $L) $(grep -oE 'binaries probed.*' $L | grep -oE '[0-9]+ fixed' | tr '\n' ',') | $(grep -E 'Result:|^ *[0-9.]+ +[0-9.]+ +Result' $L | tail -1 | cut -c19-200)"
done; done
