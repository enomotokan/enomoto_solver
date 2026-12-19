#!/bin/bash
# mzzv42z の暫定解の記録の直しの fuzz 一式 (TAGS=d、env なしの既定)。analysis/trgain_20261212/fuzz_all.sh の写しで出力先だけ変えた。
# fuzzthreads の一式 (1T・4T)、支配列の fuzz (2000 問、1T・4T)、symrestart 300 問 (1T・4T)。リポジトリの根から: TAGS=d bash analysis/mzzv42z_inc_20261219/fuzz_all.sh
cd "$(dirname "$0")/../.."
D=analysis/mzzv42z_inc_20261219
B="ENOMOTO_MIP_PRELCG=APQJUK ENOMOTO_MIP_ROOTLCG=lo ENOMOTO_MIP_ROOTRESTART2=me ENOMOTO_MIP_ROOTLPP=twx"
for TAG in ${TAGS:-u}; do
  case $TAG in c) E="";; e) E="";; u) E="$B ENOMOTO_MIP_RLPPU=a";; n) E="$B";; d) E="";; z) E="ENOMOTO_MIP_LCGZERO=pl";; p) E="ENOMOTO_MIP_PROPROW=p";; esac
  for t in 1 4; do
    O=$D/fuzz_${TAG}_t$t.out
    grep -q "^== all done" $O 2>/dev/null && continue
    : > $O
    ORBGRP_ENV="$E" TAG=rlpp_$TAG bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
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
