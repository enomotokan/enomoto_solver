#!/bin/bash
# ENOMOTO_MIP_RSTINC=1 の確かめ: check_default (既定・RSTINC=1)、fuzz 一式 1T・4T (RSTINC=1)。rstnofj_20261222/run_check.sh の写し。
# リポジトリの根から: bash analysis/restartinc_20261222/run_check.sh。結果まで出た段は飛ばす。1 本ずつ (並べない)。
cd "$(dirname "$0")/../.."
D=analysis/restartinc_20261222
E="${RBAL_E:-ENOMOTO_MIP_RSTINC=1}"
T="${RBAL_TAG:-rinc}"  # 出力の名前 (check_default_<T>.out・fuzz_<T>_t<スレッド>.out)
export OPENBLAS_NUM_THREADS=1
for a in def $T; do
  O=$D/check_default_$a.out
  grep -q . $O 2>/dev/null && continue
  if [ $a = def ]; then python3 analysis/protoscreen_20261124/check_default.py > $O 2>&1; else python3 analysis/protoscreen_20261124/check_default.py $E > $O 2>&1; fi
done
for t in 1 4; do
  O=$D/fuzz_${T}_t$t.out
  grep -q "^== all done" $O 2>/dev/null && continue
  : > $O
  ORBGRP_ENV="$E" TAG=$T bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
  echo "== all done" >> $O
done
