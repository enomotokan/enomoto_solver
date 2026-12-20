#!/bin/bash
# ENOMOTO_MIP_DUALEQ_CS=1 の確かめ: check_default (既定・CS)、fuzz 一式 1T・4T、symrestart 300、fuzz_dualeqcs 3000 1T・4T。
# 作業木 es_slow の根から: bash analysis/slow_coll_20261219/dualeqcs/run_check.sh。結果まで出た段は飛ばす。1 本ずつ (並べない)。
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/dualeqcs
E="ENOMOTO_MIP_DUALEQ_CS=1"
export OPENBLAS_NUM_THREADS=1
for a in def cs; do
  O=$D/check_default_$a.out
  grep -q . $O 2>/dev/null && continue
  if [ $a = def ]; then python3 analysis/protoscreen_20261124/check_default.py > $O 2>&1; else python3 analysis/protoscreen_20261124/check_default.py $E > $O 2>&1; fi
done
for t in 1 4; do
  O=$D/fuzz_cs_t$t.out
  grep -q "^== all done" $O 2>/dev/null && continue
  : > $O
  ORBGRP_ENV="$E" TAG=dualeqcs bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
  echo "== domcol (t$t)" >> $O
  ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3 ) >> $O
  echo "== dualeqcs (t$t)" >> $O
  ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t python3 $D/fuzz_dualeqcs.py 3000 0 2>&1 | tail -12 ) >> $O
  echo "== all done" >> $O
done
O=$D/fuzz_symrestart_cs.out
for t in 1 4; do
  grep -q "^== symrestart_t$t done" $O 2>/dev/null && continue
  for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
  echo "== symrestart_t$t ($E)" >> $O
  env $E THREADS=$t bash analysis/knowstore_20261208/fuzz_symrestart.sh 300 >> $O 2>&1
  echo "== symrestart_t$t done" >> $O
done
echo ALLDONE
