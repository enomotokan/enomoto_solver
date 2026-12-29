#!/bin/bash
# 全列挙との突き合わせをまとめて: bash fuzzall.sh 出力 (輪の伝播を入れて、1T・4T、並べ直しの有無、部分巡回のカットとの組、慎重な形)
cd "$(dirname "$0")"; export PYTHONPATH=${CYC_SRC:-/home/user/es_cyc}/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_CYCRULE=1; O=$1
r() { echo "# $*" >> $O; env "${@:5}" python3 fuzz.py $1 $2 $3 $4 >> $O 2>&1; }
r 6000 0 1 small A=1; r 2000 10000 1 ring A=1; r 2000 20000 1 ring ENOMOTO_MIP_REORDER=0
r 3000 100000 1 small ENOMOTO_MIP_REORDER=0; r 3000 200000 1 small ENOMOTO_MIP_MTZ=s
r 2000 300000 4 small A=1; r 1000 10000 4 ring A=1; r 1000 40000 4 ring A=1
r 2000 400000 1 small ENOMOTO_MIP_PRELCG=0 ENOMOTO_MIP_PROBE=0
