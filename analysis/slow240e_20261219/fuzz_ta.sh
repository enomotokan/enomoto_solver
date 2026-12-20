#!/bin/bash
# 試作 ENOMOTO_MIP_SPARSIFY_TIE=a の誤答の fuzz 一式 (HEAD5 の依頼 2026-12-19)。analysis/proprow_20261212/fuzz_all.sh の写し:
# fuzzthreads の一式 (1T・4T、analysis/orbgrp_20261209/fuzz_default_og.sh)、支配列の fuzz (fuzz_domcol 2000 問、1T・4T)、symrestart 300 問 (1T・4T)。
# リポジトリの根から: bash analysis/slow240e_20261219/fuzz_ta.sh。出力は analysis/slow240e_20261219/fuzz_ta_*.out。結果まで出た本は飛ばす。
cd "$(dirname "$0")/../.."
D=analysis/slow240e_20261219
E="ENOMOTO_MIP_SPARSIFY_TIE=a"
for t in 1 4; do
  O=$D/fuzz_ta_t$t.out
  grep -q "^== all done" $O 2>/dev/null && continue
  : > $O
  ORBGRP_ENV="$E" TAG=tie_a bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
  echo "== domcol (t$t)" >> $O
  ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3 ) >> $O
  echo "== all done" >> $O
done
O=$D/fuzz_ta_symrestart.out
for t in 1 4; do
  grep -q "^== symrestart_t$t done" $O 2>/dev/null && continue
  for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
  echo "== symrestart_t$t ($E)" >> $O
  env $E THREADS=$t bash analysis/knowstore_20261208/fuzz_symrestart.sh ${N:-300} >> $O 2>&1
  echo "== symrestart_t$t done" >> $O
done
echo ALLDONE
