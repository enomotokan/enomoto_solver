#!/bin/bash
# DWBOUND (SUBCOMPACT の試作) の検査: bash dw.sh 文字の組... (例 1vhce 1vhcex)。dwb の 300 問 (/home/user/mf_mps5、種 1〜300)、60 秒、種 0
# 各組を 4T (揺らぎ 1,20) → 1T (揺らぎ無し) の順に流す。出力は dw_組_4T_JJTM.jsonl / dw_組_1T_JJTM.jsonl、真の値は truedw_JJTM.jsonl
D=$(cd "$(dirname "$0")" && pwd); P=$(ls /home/user/mf_mps5/dwb_*.mps | sort -V)
for a in "$@"; do
  for th in 4 1; do
    J=""; [ $th = 4 ] && J="ENOMOTO_T_MIP_JITTER=1,20"
    MF_ENV="$J ENOMOTO_MIP_DWBOUND=$a" MF_LOG=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=${PYP:-/home/user/es_fx/python} \
      python3 $D/run.py $D/dw_${a}_${th}T_JJTM.jsonl $D/truedw_JJTM.jsonl $th 0 60 $P
  done
done
