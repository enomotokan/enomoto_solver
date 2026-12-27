#!/bin/bash
# 使い方: cg.sh 名 作業木 問題 [札=値 ...]: cachegrind で L1 (48 KB)・L2 (2 MB) の外れを数える (時間の上限は 1e5 秒)。出力は $CGOUT/<名>.<問題>.cg
n=$1; w=$2; p=$3; shift 3; O=${CGOUT:?}
[ -s $O/$n.$p.txt ] && exit 0
env "$@" OPENBLAS_NUM_THREADS=1 PYTHONPATH=$w/python ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 PYTHONMALLOC=malloc valgrind --tool=cachegrind --cache-sim=yes --I1=32768,8,64 --D1=49152,12,64 --LL=2097152,16,64 --cachegrind-out-file=$O/$n.$p.cg \
  python3 $w/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/$p.mps --time-limit 100000 --threads 1 > $O/$n.$p.json 2> $O/$n.$p.log
cg_annotate $O/$n.$p.cg > $O/$n.$p.txt 2>&1
echo "$(date -u +%H:%M) $n $p $(tail -c 300 $O/$n.$p.json | grep -o '"nodes": [0-9]*')"
