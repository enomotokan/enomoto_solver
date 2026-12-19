#!/bin/bash
# 並べて回す: batch.sh <tool> <スレッド数> <上限秒> <同時数> <出力の場所> 問題...
TOOL=$1; TH=$2; TL=$3; PAR=$4; OD=$5; shift 5
mkdir -p $OD
D=$(dirname $(readlink -f $0))
printf '%s\n' "$@" | xargs -P $PAR -I{} bash -c "r=\$($D/prof.sh $TOOL {} $TH $TL $OD/{}_t$TH); echo \"{} \$r\" >> $OD/results_${TOOL}_t$TH.txt"
