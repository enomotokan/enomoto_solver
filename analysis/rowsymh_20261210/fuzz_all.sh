#!/bin/bash
# ROWSYMH 段 2 の確かめ (計測の worktree の根から。版を入れた python を PATH の先に置く)。
# 組 rh (ROWSYMH=h、1T・4T 共通の入れ替え) と cxrf (SYMKEEP=cx + ROWSYMH=f、4T の FJ・LM の再始動まで) で、
# fuzzthreads の一式 (1T・4T、analysis/orbgrp_20261209/fuzz_default_og.sh)、支配列の fuzz (fuzz_domcol 2000 問、1T・4T)、
# 再スタートを早めた対称性の fuzz (symrestart 300 問、1T・4T)。出力は analysis/rowsymh_20261210/fuzz_<組>_*.out。結果まで出た本は飛ばす。
cd "$(dirname "$0")/../.."
D=analysis/rowsymh_20261210
for TAG in ${TAGS:-rh cxrf}; do
  case $TAG in g) E="ENOMOTO_MIP_ROWSYMH=g";; rh) E="ENOMOTO_MIP_ROWSYMH=h";; cxrf) E="ENOMOTO_MIP_SYMKEEP=cx ENOMOTO_MIP_ROWSYMH=f";; esac
  for t in 1 4; do
    O=$D/fuzz_${TAG}_t$t.out
    grep -q "^== all done" $O 2>/dev/null && continue
    : > $O
    ORBGRP_ENV="$E" TAG=rs_$TAG bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
    echo "== domcol (t$t)" >> $O
    ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3 ) >> $O
    echo "== all done" >> $O
  done
  O=$D/fuzz_symrestart_$TAG.out
  for t in 1 4; do
    grep -q "^== symrestart_t$t done" $O 2>/dev/null && continue
    for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
    echo "== symrestart_t$t ($E)" >> $O
    env $E THREADS=$t bash analysis/knowstore_20261208/fuzz_symrestart.sh ${N:-300} >> $O 2>&1
    echo "== symrestart_t$t done" >> $O
  done
done
echo ALLDONE
