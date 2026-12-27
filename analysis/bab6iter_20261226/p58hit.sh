#!/bin/bash
# P58 の 1 問を 1T・種 1・120 秒で数えるだけの札 (cn) つきで解き、求解全体で消せる行を数える: bash p58hit.sh <作業木> <問題>
cd $1; p=$2; e=$(mktemp); for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD/python ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_ROWDOM_PRE=cn python3 scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/$p.mps --time-limit 120 --threads 1 > /dev/null 2> $e
echo "$p 根の LP の前 $(sed '/solving the root LP/q' $e | grep -o 'ROWDOM_PRE c: dropped [0-9]*' | awk '{s+=$4}END{print s+0}') 全体 $(grep -o 'ROWDOM_PRE c: dropped [0-9]*' $e | awk '{s+=$4}END{print s+0}') 主の大きさ $(grep -m1 -o 'ROWDOM_PRE c: dropped.*' $e | cut -c1-60)"; rm $e
