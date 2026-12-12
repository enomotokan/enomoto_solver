#!/bin/bash
# LIFTSPP がどの問題で行を持ち上げるかの調べ (P58 と lcgproof の 19 問、1T・20 秒、ログの LIFTSPP の行だけ見る)。リポジトリの根から
cd "$(dirname "$0")/../.."
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
export OPENBLAS_NUM_THREADS=1
P="$(cat analysis/rowsymh_20261210/p58.txt) 10teams assign1-5-8 bnatt500 chromaticindex1024-7 chromaticindex512-7 glass-sc mas74 mas76 mik-250-20-75-4 milo-v12-6-r2-40-1 misc07 neos-2978193-inde neos-3555904-turama neos5 neos859080 net12 noswot ns1208400 wachplan"
for p in $(echo $P | tr ' ' '\n' | sort -u); do
  f=.miplib_cache/$p.mps; [ -f $f ] || f=$(ls .miplib_cache/$p.mps* 2>/dev/null | head -1)
  l=$(ENOMOTO_MIP_LIFTSPP=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_LOG=1 timeout 120 .venv/bin/python scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 20 --threads 1 2>&1 >/dev/null | grep "LIFTSPP: lifted" | head -1 | grep -oE "lifted [0-9]+ rows with [0-9]+ new nonzeros.*dropped")
  echo "$p | $l"
done
