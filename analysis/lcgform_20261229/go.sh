#!/bin/bash
# 段 1 の計測を順に (直列)。使い方: bash analysis/lcgform_20261229/go.sh
cd "$(dirname "$0")/../.."
D=analysis/lcgform_20261229; R="python3 $D/run.py"
M="$(git rev-parse --git-dir)/measuring"; printf 'pid %s\nwhat lcgform 段 1\n' $$ > "$M"; trap 'rm -f "$M"' EXIT
$R $(for p in $(cat $D/problems.txt); do echo $p:4:120:1:cuts; done)
while read -r a ps; do $R $(for p in $ps; do echo $p:4:120:1:$a; done); done < $D/problems_ref.txt
$R $(for p in $(cat $D/problems_1t.txt); do echo $p:1:120:1:cuts; done)
echo ALLDONE
