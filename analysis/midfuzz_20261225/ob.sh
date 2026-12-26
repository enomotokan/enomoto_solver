#!/bin/bash
# OBJUB (WIDECOEF の試作) の腕を順に回す: bash ob.sh 腕... (腕: base / acn / an / acnl / kcn / acnC。末尾の A は ENOMOTO_T_MIP_OBJUB_C_ALL=1 を足す (解が良くなるたびに再スタート))
# 問題: mmx 20・mmo 30 (/home/user/mf_mps4) と pcmax・rcmax 各 30 (/home/user/mf_mps)。4T、種 0、60 秒、ジッター 1,20
D=$(cd "$(dirname "$0")" && pwd)
P=$(ls /home/user/mf_mps4/*.mps /home/user/mf_mps/pcmax_*.mps /home/user/mf_mps/rcmax_*.mps)
for a in "$@"; do
  case $a in base) E="";; *A) E="ENOMOTO_MIP_OBJUB=${a%A} ENOMOTO_T_MIP_OBJUB_C_ALL=1";; *) E="ENOMOTO_MIP_OBJUB=$a";; esac
  MF_ENV="ENOMOTO_T_MIP_JITTER=1,20 $E" MF_LOG=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=${PYP:-/home/user/es_fx/python} \
    python3 $D/run.py $D/ob_${a}_JJTM.jsonl $D/trueob_JJTM.jsonl 4 0 60 $P
done
