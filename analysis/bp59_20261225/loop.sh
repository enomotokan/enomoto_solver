#!/bin/bash
# bash loop.sh <腕の名> <スレッド> "<種>" [NAME=値 ...]: 結果は res.txt、ログは log_run/<腕>_s<種>.log
cd "$(dirname "$0")"; A=$1 T=$2 S=$3; shift 3
for s in $S; do L=log_run/${A}_t${T}_s$s.log; r=$(env ENOMOTO_MIP_TAINTDIAG=1 "$@" python3 one.py $T $s 120 2>$L | tail -1); echo "$A $r" | tee -a res.txt; done
