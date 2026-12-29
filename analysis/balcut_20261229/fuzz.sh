#!/bin/bash
# bash fuzz.sh 腕 件数(1 本あたり) 開始の種 スレッド数 本数: 並べて回す
cd "$(dirname "$0")"; for k in $(seq 0 $(($5-1))); do PYTHONPATH=../../python LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_BALCUT=$1 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_ROOTLCG=0 python3 fuzz.py $2 $(($3+k*$2)) $4 2>&1 | grep "^T\|^BAD\|Error" | sed "s/^/$1 /" & done; wait
