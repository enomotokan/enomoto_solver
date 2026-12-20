#!/bin/bash
# nsrand-ipx の案 A (目的の刻み) の確かめ: 試作 ENOMOTO_MIP_DUAL_TIGHT_INEQ=1 を check_default・fuzz 一式 1T・4T・P58 1T・4T 600 秒 (既定と同じ台で並べる) で測る。
# 作業木 es_slow (759cb081d のビルド) の根から: bash analysis/slow_coll_20261219/objstep/run_all.sh。結果まで出た段は飛ばす。1 本ずつ (並べない)。
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/objstep
E="ENOMOTO_MIP_DUAL_TIGHT_INEQ=1"
export OPENBLAS_NUM_THREADS=1
for a in def dt; do
  O=$D/check_default_$a.out
  grep -q . $O 2>/dev/null && continue
  if [ $a = def ]; then python3 analysis/protoscreen_20261124/check_default.py > $O 2>&1; else python3 analysis/protoscreen_20261124/check_default.py $E > $O 2>&1; fi
done
for t in 1 4; do
  O=$D/fuzz_dt_t$t.out
  grep -q "^== all done" $O 2>/dev/null && continue
  : > $O
  ORBGRP_ENV="$E" TAG=objstep_dt bash analysis/orbgrp_20261209/fuzz_default_og.sh $t >> $O 2>&1
  echo "== domcol (t$t)" >> $O
  ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done; env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3 ) >> $O
  echo "== all done" >> $O
done
O=$D/fuzz_symrestart_dt.out
for t in 1 4; do
  grep -q "^== symrestart_t$t done" $O 2>/dev/null && continue
  for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
  echo "== symrestart_t$t ($E)" >> $O
  env $E THREADS=$t bash analysis/knowstore_20261208/fuzz_symrestart.sh 300 >> $O 2>&1
  echo "== symrestart_t$t done" >> $O
done
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
export SCC_SRC=$(git rev-parse --short=9 HEAD) RP_PROBS=$P
RP_OUT=../slow_coll_20261219/objstep/res_p58_t1.jsonl python3 analysis/rootlpp_20261209/run.py D,DT 1 1 600
RP_OUT=../slow_coll_20261219/objstep/res_p58_t4.jsonl python3 analysis/rootlpp_20261209/run.py D,DT 4 1 600
echo ALLDONE
