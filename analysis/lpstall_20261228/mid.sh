#!/bin/bash
# 根だけ (1T、300 秒) を ENOMOTO_MIP_LPSCALE_MID=<0|1|s> (と 5 番目以降の変数) で: bash mid.sh <版> <問題> <値> <種> [NAME=値…]
v=$1 p=$2 m=$3 s=$4; shift 4
env PYTHONPATH=$v/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REORDER=0 ENOMOTO_DIAG_LPLONG=1 ENOMOTO_MIP_LPSCALE_MID=$m ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_NODE_LIMIT=1 "$@" timeout 420 python3 $v/scripts/run_miplib_benchmark.py --worker-ours ../../.miplib_cache/$p.mps --time-limit 300 --threads 1 2>&1 | gzip > logs/mid_${p}_$m${TAG}_s$s.log.gz
z=logs/mid_${p}_$m${TAG}_s$s.log.gz
echo "$p $m$TAG 種$s | カットの終わり $(zcat $z | grep -oE 'cut round [0-9]+:.*\([0-9.]+s\)' | tail -1 | grep -oE '\([0-9.]+s\)$') $(zcat $z | grep 'cut loop done' | grep -oE 'obj .*') | $(zcat $z | grep -E '^LPSCALE_MID' | head -2 | tr '\n' ' ') | 捨て $(zcat $z | grep -c '^LPRETRY') | $(zcat $z | grep -oE '"time": [0-9.]+')"
