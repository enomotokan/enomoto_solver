#!/bin/bash
# CLRSYM の既定化 (2026-12-12) の fuzz 一式。TAGS=d (env なしの既定) で回す。analysis/trgain_20261212/fuzz_all.sh の写しに、色の問題の fuzz (fuzz_color 400 問、1T・4T) を足した。
# 土台は新しい既定 (PRELCG=APQJUK・ROOTLCG=lo・ROOTRESTART2=me・ROOTLPP=twx) を env で置いたもの。analysis/rowsymh_20261210/fuzz_all.sh の写し:
# fuzzthreads の一式 (1T・4T、analysis/orbgrp_20261209/fuzz_default_og.sh)、支配列の fuzz (fuzz_domcol 2000 問、1T・4T)、symrestart 300 問 (1T・4T)。
# リポジトリの根から: bash analysis/rootlpp_20261209/fuzz_all_u.sh。出力は analysis/rootlpp_20261209/fuzz_<組>_*.out。結果まで出た本は飛ばす。
cd "$(dirname "$0")/../.."
D=analysis/clrsym_20261212
B="ENOMOTO_MIP_PRELCG=APQJUK ENOMOTO_MIP_ROOTLCG=lo ENOMOTO_MIP_ROOTRESTART2=me ENOMOTO_MIP_ROOTLPP=twx"
for TAG in ${TAGS:-u}; do
  case $TAG in u) E="$B ENOMOTO_MIP_RLPPU=a";; n) E="$B";; d) E="";; z) E="ENOMOTO_MIP_LCGZERO=pl";; p) E="ENOMOTO_MIP_PROPROW=p";; esac
  for t in 1 4; do
    O=$D/fuzz_${TAG}_t$t.out
    grep -q "^== all done" $O 2>/dev/null && continue
    : > $O
    ORBGRP_ENV="$E" TAG=clr_$TAG bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
    echo "== domcol (t$t)" >> $O
    ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3 ) >> $O
    echo "== fuzz_color (t$t)" >> $O
    ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t python3 $D/fuzz_color.py 400 0 2>/dev/null | grep -E "MISMATCH|done" ) >> $O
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
