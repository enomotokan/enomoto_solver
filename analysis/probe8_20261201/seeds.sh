#!/bin/bash
# 種を変えた比べ: bash seeds.sh 秒 問題 種...  (4 スレッド、def と ENOMOTO_MIP_PRB_RESUME=1、ログは logs_seeds/<問題>_<札>_s<種>.log、既にあれば回さない)
D=$(dirname "$0"); TL=$1; p=$2; shift 2; mkdir -p $D/logs_seeds
for s in "$@"; do for v in def:ENOMOTO_MIP_DUMMY=1 res:ENOMOTO_MIP_PRB_RESUME=1; do
  t=${v%%:*}; e=${v#*:}; L=$D/logs_seeds/${p}_${t}_s$s.log
  grep -q "finish done" $L 2>/dev/null && continue
  TL=$TL python3 $D/tline.py $p $L $e ENOMOTO_T_MIP_SEED=$s >/dev/null
  echo "$p s$s $t $(grep -oE 'Presolve: .*' $L | head -1 | grep -oE '[0-9.]+s\)') fin $(grep 'finish done' $L | head -1 | awk '{print $2}') $(grep -oE 'nodes +[0-9]+ open +[0-9]+ lb [-0-9.e]+ ub [-0-9.e]+' $L | tail -1) restarts $(grep -c 'MIP: restart [0-9] (' $L)"
done; done
