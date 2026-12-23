#!/bin/bash
# 候補 Q の段 1: P58 を既定 (RSTQ 切) の 1T・30 秒で回し、早めの再スタートの関門が閾値で止めた回 (`MIP: RSTQ h` の行) を数える。
# 作業木 $1 (版 3c5c971f16 以降) で、リポジトリの analysis/dynparam_20261223/rstq から: bash scan.sh <作業木>
set -u
WT=$1; OUT=scan.tsv; : > $OUT
export OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
for p in $(python3 -c "import sys;sys.path.insert(0,'../../cbcimpl_20261029');import probs;print(' '.join(probs.PROBS))"); do
  ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 timeout 120 python3 $WT/scripts/run_miplib_benchmark.py --worker-ours ../../../.miplib_cache/$p.mps --time-limit 30 --threads 1 2>/tmp/rstq_scan.log >/dev/null
  n=$(grep -c "^MIP: RSTQ h" /tmp/rstq_scan.log); e=$(grep -c "^MIP: early restart:" /tmp/rstq_scan.log); hr=$(grep -c "ROOTRESTART2 heur resume check" /tmp/rstq_scan.log)
  echo -e "$p\t$n\t$e\t$hr\t$(grep -m3 '^MIP: RSTQ h' /tmp/rstq_scan.log | cut -c1-120 | tr '\n' '|')" >> $OUT
done
