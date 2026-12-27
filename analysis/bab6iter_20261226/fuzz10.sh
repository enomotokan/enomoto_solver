#!/bin/bash
# 札 ROWDOM_PRE=c が実際に行を消す fuzz (作業木の根から: [MODE=e] bash fuzz10.sh <ログの置き場>。MODE = ROWDOM_PRE の値、既定は c)。消した行・書き換えた行を数える。
set -u; L=$1; M=${MODE:-c}; mkdir -p $L
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_ROWDOM_PRE=$M PYTHONPATH=$PWD/python
for t in 1 4; do for f in covclique clique binpack; do
  ENOMOTO_MIP_THREADS=$t python3 scripts/mip_fuzz_$f.py $([ $f = binpack ] && echo 300 || echo 1000) 5000 > $L/${f}_$t.log 2>&1
  echo "$f ${t}T: $(grep -vE '^MIP|^HNF|^LCG' $L/${f}_$t.log | grep '^bad' | tail -1 | cut -c1-90) | 消した回 $(grep -c "ROWDOM_PRE $M: dropped [1-9]" $L/${f}_$t.log)、行 $(grep -o "ROWDOM_PRE $M: dropped [0-9]*" $L/${f}_$t.log | awk '{s+=$4}END{print s+0}')、書き換えた回 $(grep -c 'PROPROW s: (a) rewrote [1-9]' $L/${f}_$t.log)、消した直後に書き換えた回 $(grep -A3 "ROWDOM_PRE $M: dropped [1-9]" $L/${f}_$t.log | grep -c 'PROPROW s: (a) rewrote [1-9]')"
done; done
