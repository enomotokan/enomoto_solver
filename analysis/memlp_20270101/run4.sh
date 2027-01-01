#!/bin/bash
# 残りを 1 本ずつ: bash run4.sh <腕> <版> <印> <秒> <問題の種類:名前...>
H=$(cd "$(dirname "$0")"; pwd); A=$1; V=$2; N=$3; TL=$4; shift 4
for x in "$@"; do python3 $H/memrun.py /home/user/data/run/${x#*:}_$N $A $V /home/user/data/raw/${x#*:}.mps ${x%%:*} $TL 4; done
echo 全部済み
