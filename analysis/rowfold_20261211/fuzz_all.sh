#!/bin/bash
# ROWFOLD の確かめ (リポジトリの根から、版を入れた python で。PYTHONPATH で別に組んだ版を読ませてもよい): bash analysis/rowfold_20261211/fuzz_all.sh
# 組 rf (ENOMOTO_MIP_ROWFOLD=1、FJ・Local-MIP の失敗の後に畳んだ問題で回す形) と rfm (=m、根の LP の前に畳んだ MIP をサブ MIP で解く前の形) で、
# fuzzthreads の一式 (1T・4T、analysis/orbgrp_20261209/fuzz_default_og.sh)、支配列の fuzz (fuzz_domcol 2000 問、1T・4T)、
# 目的だけで対称性を崩した割当の fuzz (scripts/mip_fuzz_symmetric.py、FUZZ_ROWCOST=1 と 4、各 200 問、1T・4T)。
# 出力は analysis/rowfold_20261211/fuzz_<組>_t<スレッド数>.out。結果まで出た本は飛ばす。highspy の版の行 (HIGHSPY: ...) も残る。
cd "$(dirname "$0")/../.."
D=analysis/rowfold_20261211
for TAG in ${TAGS:-rf rfm}; do
  case $TAG in rf) E="ENOMOTO_MIP_ROWFOLD=1";; rfm) E="ENOMOTO_MIP_ROWFOLD=m";; rfe) E="ENOMOTO_MIP_ROWFOLD=me";; rft) E="ENOMOTO_MIP_ROWFOLD=mt";; esac
  for t in 1 4; do
    O=$D/fuzz_${TAG}_t$t.out
    grep -q "^== all done" $O 2>/dev/null && continue
    : > $O
    python3 -c "import importlib.metadata as m; print('HIGHSPY:', m.version('highspy'))" >> $O
    ORBGRP_ENV="$E" TAG=rf_$TAG bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
    echo "== domcol (t$t)" >> $O
    ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3 ) >> $O
    for rc in 1 4; do
      echo "== symmetric rowcost $rc (t$t)" >> $O
      ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E FUZZ_ROWCOST=$rc ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0 2>&1 | tail -3 ) >> $O
    done
    echo "== all done" >> $O
  done
done
echo ALLDONE
