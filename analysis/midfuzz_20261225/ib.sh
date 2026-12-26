#!/bin/bash
# IMPLBTOL (WIDECOEF の試作) の新しい型の検査: bash ib.sh 腕... (腕: base / ib)。ibf・ibd・ibc・ibe 各 20 問 (/home/user/mf_mps6)、60 秒、種 0
# TH でスレッド数 (既定 1)。4T なら揺らぎ 1,20 を付ける。出力は ibn_腕_THT_JJTM.jsonl、真の値は trueib_JJTM.jsonl
D=$(cd "$(dirname "$0")" && pwd); P=$(ls /home/user/mf_mps6/*.mps | sort -V); TH=${TH:-1}; J=""; [ $TH != 1 ] && J="ENOMOTO_T_MIP_JITTER=1,20"
for a in "$@"; do
  case $a in base) E="";; ib) E="ENOMOTO_MIP_IMPLBTOL=1 ENOMOTO_MIP_IMPLBTOL_LOG=1";; esac
  MF_ENV="$J $E" MF_LOG=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=${PYP:-/home/user/es_fx/python} python3 $D/run.py $D/ibn_${a}_${TH}T_JJTM.jsonl $D/trueib_JJTM.jsonl $TH 0 60 $P
done
