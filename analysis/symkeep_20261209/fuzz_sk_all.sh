#!/bin/bash
# SYMKEEP=cdx の確かめ一式 (リポジトリの根から): fuzzthreads の一式 (1T・4T、続きから回せる) と、再スタートを早めた対称性の fuzz
# (analysis/knowstore_20261208/fuzz_symrestart.sh と同じ設定、1T・4T 300 問、結果まで出た本は飛ばす)
cd "$(dirname "$0")/../.."
D=analysis/symkeep_20261209
for t in 1 4; do
  touch $D/fuzz_sk_t$t.out
  OUT=$D/fuzz_sk_t$t.out bash $D/fuzz_default_sk.sh $t >> $D/fuzz_sk_t$t.out 2>&1
done
touch $D/fuzz_symrestart_sk.out
for t in 1 4; do
  grep -q "^== symrestart_t$t done" $D/fuzz_symrestart_sk.out && continue
  for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
  echo "== symrestart_t$t" >> $D/fuzz_symrestart_sk.out
  ENOMOTO_MIP_SYMKEEP=cdx THREADS=$t bash analysis/knowstore_20261208/fuzz_symrestart.sh ${N:-300} >> $D/fuzz_symrestart_sk.out 2>&1
  echo "== symrestart_t$t done" >> $D/fuzz_symrestart_sk.out
done
echo ALLDONE
