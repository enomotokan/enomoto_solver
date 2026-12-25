#!/bin/bash
# 問題の並びを切 (a0)・入 (a1 = TAINTANA + TAINTREOPEN) で 1 本ずつ回す: bash runset.sh <出力の名> <スレッド数> <秒> "<種 ...>" "<腕 0 1>" 問題...
# 同じ (問題, 種) の腕は続けて回し、種ごとに順を入れ替える。1 行 = 腕、結果の JSON、LCGTHREAD の行ごとの捨てた回数・初めに捨てた秒・上限に当たった回数
set -u; cd "$(dirname "$0")/../.."; export PYTHONPATH=$PWD/python; W=analysis/comp07_20261225
O=$W/$1.txt; T=$2 S=$3 SEEDS=$4 ARMS=$5; shift 5; mkdir -p $W/log_run
for n in "$@"; do for s in $SEEDS; do A=$ARMS; [ $((s % 2)) = 0 ] && A=$(echo $ARMS | tr ' ' '\n' | tac | tr '\n' ' ')
for a in $A; do
grep -q "^a$a .*\"name\": \"$n\", \"th\": $T, \"seed\": \"$s\"" $O 2>/dev/null && continue
L=$W/log_run/${n}_t${T}_s${s}_a$a.log
r=$(ENOMOTO_MIP_TAINTANA=$a ENOMOTO_MIP_TAINTREOPEN=$a python3 $W/onerun.py $n $T $s $S 2>$L | tail -1)
echo "a$a $r | $(grep 'LCGTHREAD: {' $L | sed -E 's/.*"dropped": ([0-9]+), "drop_at": ([^,]+), "work_cap": ([0-9]+).*/drop \1 at \2 cap \3;/' | tr '\n' ' ')" >> $O
gzip -f $L
done; done; done
