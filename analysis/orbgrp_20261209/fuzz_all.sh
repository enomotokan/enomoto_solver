#!/bin/bash
# ORBGRP の確かめ一式 (計測の worktree の根から。版を入れた python を PATH の先に置く):
# 組 m (ORBGRP=m) と cxm (SYMKEEP=cx・ORBGRP=m) で、fuzzthreads の一式 (1T・4T) と、再スタートを早めた対称性の fuzz (1T・4T 300 問)。
# 出力は analysis/orbgrp_20261209/fuzz_<組>_t<スレッド>.out と fuzz_symrestart_<組>.out。結果まで出た本は飛ばす。
cd "$(dirname "$0")/../.."
D=analysis/orbgrp_20261209
for TAG in m cxm; do
  case $TAG in m) E="ENOMOTO_MIP_ORBGRP=m";; cxm) E="ENOMOTO_MIP_SYMKEEP=cx ENOMOTO_MIP_ORBGRP=m";; esac
  for t in 1 4; do
    O=$D/fuzz_${TAG}_t$t.out
    grep -q "^== all done" $O 2>/dev/null && continue
    : > $O
    ORBGRP_ENV="$E" TAG=$TAG bash $D/fuzz_default_og.sh $t >> $O 2>&1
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
