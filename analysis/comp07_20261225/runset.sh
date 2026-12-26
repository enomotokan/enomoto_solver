#!/bin/bash
# 問題の並びを切 (a0)・TAINTANA だけ (aA)・両方入り (a1)・否定の節を木へ渡さない TAINTANA=1k (aK) で 1 本ずつ回す: bash runset.sh <出力の名> <スレッド数> <秒> "<種 ...>" "<腕 0 A 1>" 問題...
# 同じ (問題, 種) の腕は続けて回し、種ごとに順を入れ替える。1 行 = 腕、結果の JSON、LCGTHREAD の行ごとの捨てた回数・初めに捨てた秒・上限に当たった回数
set -u; cd "$(dirname "$0")/../.."; export PYTHONPATH=$PWD/python; W=analysis/comp07_20261225
O=$W/$1.txt; T=$2 S=$3 SEEDS=$4 ARMS=$5; shift 5; mkdir -p $W/log_run
for n in "$@"; do for s in $SEEDS; do A=$ARMS; [ $((s % 2)) = 0 ] && A=$(echo $ARMS | tr ' ' '\n' | tac | tr '\n' ' ')
for a in $A; do
grep -q "^a$a .*\"name\": \"$n\", \"th\": $T, \"seed\": \"$s\"" $O 2>/dev/null && continue
L=$W/log_run/${n}_t${T}_s${s}_a$a.log
[ $a = 0 ] && ana=0 || ana=1; [ $a = K ] && ana=1k; [ $a = B ] && ana=1b; [ $a = 1 ] && reo=1 || reo=0
r=$(ENOMOTO_MIP_TAINTANA=$ana ENOMOTO_MIP_TAINTREOPEN=$reo python3 $W/onerun.py $n $T $s $S 2>$L | tail -1)
echo "a$a $r | $(grep 'LCGTHREAD: {' $L | sed -E 's/.*"dropped": ([0-9]+), "drop_at": ([^,]+), "work_cap": ([0-9]+).*/drop \1 at \2 cap \3;/' | tr '\n' ' ')" >> $O
gzip -f $L
done; done; done
