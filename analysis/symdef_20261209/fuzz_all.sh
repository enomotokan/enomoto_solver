#!/bin/bash
# symdef の確かめ (既定化の判断材料。計測の worktree の根から。版を入れた python を PATH の先に置く):
# 組 cxm (SYMKEEP=cx・ORBGRP=m) と def (ORBGRP=0、12-10 までの既定) で (TAGS=newdef なら 12-10 からの既定そのもの、環境変数なし)、fuzzthreads の一式 (1T・4T) と、再スタートを早めた対称性の fuzz (1T・4T 300 問)。
# fuzzthreads の一式は analysis/orbgrp_20261209/fuzz_default_og.sh (ログは analysis/orbgrp_20261209/fuzz_logs/<組>/、コミットしない)。
# 出力は analysis/symdef_20261209/fuzz_<組>_t<スレッド>.out と fuzz_symrestart_<組>.out。結果まで出た本は飛ばす。
cd "$(dirname "$0")/../.."
D=analysis/symdef_20261209
for TAG in ${TAGS:-cxm def}; do
  case $TAG in def) E="ENOMOTO_MIP_ORBGRP=0";; newdef) E="";; cxm) E="ENOMOTO_MIP_SYMKEEP=cx ENOMOTO_MIP_ORBGRP=m";; esac
  for t in 1 4; do
    O=$D/fuzz_${TAG}_t$t.out
    grep -q "^== all done" $O 2>/dev/null && continue
    : > $O
    ORBGRP_ENV="$E" TAG=sd_$TAG bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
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
