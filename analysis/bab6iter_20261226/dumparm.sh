#!/bin/bash
# 前処理の札を 1 つ変えて、最初の主の根の LP を <置き場>/<問題>@<腕>.mps に書いて止める (dump1.sh の札つきの形)。
# 使い方 (作業木の根から): bash dumparm.sh <置き場> <問題> <腕の名> [札=値 ...]
set -u
D=$1 p=$2 a=$3; shift 3; mkdir -p $D
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1
f=$D/$p@$a
[ -e ${f}_dump.log ] && { echo "$p@$a 済み"; exit; }
env ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_ROOTLP_SIMPLEX_DIAG=$f ENOMOTO_MIP_ROOTLP_DUMP_ONLY=1 "$@" \
  python3 scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/$p.mps --time-limit 1800 --threads 1 > ${f}_dump.out 2> ${f}_dump.log &
w=$!; t0=$(date +%s)
while kill -0 $w 2>/dev/null && ! grep -q '^ROOTLP_SIMPLEX' ${f}_dump.log && [ $(( $(date +%s)-t0 )) -lt 900 ]; do sleep 0.05; done
kill -9 $w 2>/dev/null; wait $w 2>/dev/null
echo "$p@$a $(( $(date +%s)-t0 ))s $(grep -h '^ROOTLP_SIMPLEX' ${f}_dump.log | head -1 | cut -c1-120)"
